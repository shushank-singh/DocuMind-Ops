import unittest
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, get_db
from app.memory import build_history
from app.ops_service import ResponseCache, RateLimiter
from app.rag_service import RAGService


class MemoryTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)
        self.session = session

        def db():
            with session() as connection:
                yield connection

        self.enterContext(patch.dict(main.app.dependency_overrides, {get_db: db}))
        self.rag = RAGService(semantic=False)
        self.enterContext(patch("app.agent_service.rag_service", self.rag))
        self.enterContext(patch.multiple(main, rag_service=self.rag,
                                        response_cache=ResponseCache(), rate_limiter=RateLimiter()))
        self.model = self.enterContext(patch.object(main.llm_service, "generate_reply"))
        self.model.return_value = {"reply": "OK", "input_tokens": 1, "output_tokens": 1}
        self.a, self.b = TestClient(main.app), TestClient(main.app)
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)

    def test_auto_search_from_browser_direct_and_api(self):
        question = "okay i want to know how many parameter have gpt 6.3 astra and gemeni argon"
        chat = self.send(self.a, "Hello")
        suggestion = self.a.post(f"/chats/{chat}/task", data={"content": question}).json()
        self.assertEqual(suggestion["task"], "web")
        with patch("app.main.answer_web", return_value={"reply": "From search", "sources": [],
                                                       "input_tokens": 1, "output_tokens": 2}) as web:
            for mode in ("auto", suggestion["task"]):
                response = self.a.post(f"/chats/{chat}/send", headers={"Accept": "application/json"},
                                       data={"content": question, "response_mode": mode})
                self.assertEqual(response.json()["response_mode"], "web")
            for _ in range(2):
                result = self.a.post("/api/ask", json={"question": question}).json()
                self.assertEqual(result["answer"], "From search")
                self.assertFalse(result["cached"])
            self.assertEqual(web.call_count, 4)

    def test_clock_uses_browser_offset_without_model_or_search(self):
        from datetime import datetime, timezone
        with patch("app.tasks.datetime") as clock, patch("app.main.answer_web") as web:
            instant = datetime(2026, 12, 22, 21, tzinfo=timezone.utc)
            clock.now.side_effect = lambda zone: instant.astimezone(zone)
            response = self.a.post("/chats/0/send", headers={"Accept": "application/x-ndjson, application/json"},
                                    data={"content": "today date", "utc_offset": 330}).json()
            self.assertIn("23 December 2026", response["reply"])
            self.a.post(f"/chats/{response['chat_id']}/regenerate", data={"utc_offset": 330}, follow_redirects=False)
            for q in ("today date", "what's today's date?", "what day is it today?", "current date"):
                result = self.a.post("/api/ask", json={"question": q, "utc_offset": -300}).json()
                self.assertIn("22 December 2026", result["answer"])
                self.assertFalse(result["cached"])
            self.model.assert_not_called()
            web.assert_not_called()

    @patch.dict("os.environ", {"TAVILY_API_KEY": "test-key"})
    @patch("app.web_search.urlopen")
    def test_web_search(self, fetch):
        hit = {"title": "Release", "url": "https://example.org/news", "content": "Released today"}
        payload = {"results": [dict(hit, url="javascript:bad"), hit, hit]}
        fetch.side_effect = lambda *a, **kw: BytesIO(json.dumps(payload).encode())
        chat = self.send(self.a, "private history")
        question = "Latest release?"
        data = self.a.post(f"/chats/{chat}/send", headers={"Accept": "application/x-ndjson, application/json"},
                           data={"content": question, "response_mode": "web"}).json()
        self.assertEqual(data["response_mode"], "web")
        self.assertEqual(len(data["sources"]), 1)
        self.assertIn(hit["url"], data["reply"])
        self.assertNotIn("javascript:", data["reply"])
        self.assertEqual(json.loads(fetch.call_args.args[0].data)["query"], question)
        prompt = self.model.call_args.kwargs["history"]
        self.assertIn(hit["content"], str(prompt))
        self.assertNotIn("private history", str(prompt))
        self.a.post(f"/chats/{chat}/regenerate", follow_redirects=False)
        self.send(self.a, "continue", chat)
        self.assertEqual(fetch.call_count, 2)
        for _ in range(2):
            result = self.a.post("/api/ask", json={"question": question, "response_mode": "web"}).json()
            self.assertFalse(result["cached"])
            self.assertEqual(result["sources"], data["sources"])
        self.assertEqual(fetch.call_count, 4)

    @patch.dict("os.environ", {"TAVILY_API_KEY": ""})
    @patch("app.web_search.urlopen")
    def test_search_failures_do_not_guess(self, fetch):
        def ask():
            return self.a.post("/api/ask", json={"question": "news", "response_mode": "web"}).json()["reply"]
        self.assertIn("TAVILY_API_KEY", ask())
        fetch.assert_not_called()
        with patch.dict("os.environ", {"TAVILY_API_KEY": "secret"}):
            fetch.side_effect = [TimeoutError(), BytesIO(b'{"results":[]}')]
            self.assertIn("unavailable", ask())
            self.assertIn("No usable", ask())
        self.model.assert_not_called()

    def send(self, client, text, chat=0, mode="chat"):
        response = client.post(f"/chats/{chat}/send", headers={"Accept": "application/json"},
                               data={"content": text, "mode": mode})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["chat_id"]

    def context(self):
        return [m["content"] for m in self.model.call_args.kwargs["history"]]

    def test_history_and_isolation(self):
        chat = self.send(self.a, "My name is Noor")
        self.send(self.a, "My name?", chat)
        self.assertEqual(self.context(), ["My name is Noor", "OK", "My name?"])
        self.send(self.a, "Actually, Ada", chat)
        self.send(self.a, "My name?", chat)
        self.assertIn("Actually, Ada", self.context())
        self.send(self.a, "My name?")
        self.assertEqual(self.context(), ["My name?"])
        self.assertNotEqual(self.send(self.b, "My name?", chat), chat)
        self.assertEqual(self.context(), ["My name?"])
        self.a.post(f"/chats/{chat}/regenerate", follow_redirects=False)
        self.assertEqual(self.context()[-3:], ["Actually, Ada", "OK", "My name?"])

    def test_document_access_and_deletion(self):
        chat = self.send(self.a, "Hello")
        def upload(client):
            return client.post("/documents/upload", data={"chat_id": chat},
                               files={"file": ("a.txt", b"Pickup Thursday")}, follow_redirects=False)
        self.assertEqual(upload(self.b).status_code, 404)
        self.assertEqual(upload(self.a).status_code, 303)
        self.send(self.a, "Pickup?", chat, "rag")
        self.assertIn("Thursday", self.context()[-1])
        with self.session() as db:
            self.assertEqual(self.rag.filenames(db, chat), ["a.txt"])
        calls = self.model.call_count
        self.send(self.b, "Pickup?", mode="rag")
        self.assertEqual(self.model.call_count, calls)
        self.a.post(f"/chats/{chat}/delete", follow_redirects=False)
        with self.session() as db:
            self.assertEqual(self.rag.filenames(db, chat), [])

    def test_agent(self):
        chat = self.send(self.a, "Remember teal")
        self.send(self.a, "Which color?", chat, "agent")
        self.assertIn("Remember teal", self.context())
        self.send(self.b, "Which color?", mode="agent")
        self.assertEqual(len(self.context()), 1)

    def test_agent_document_calculation(self):
        def call(name, **args):
            return {"reply": "", "input_tokens": 2, "output_tokens": 3, "tool_calls": [
                {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
        self.model.side_effect = [call("search_docs", query="tuition"),
                                  call("calculate", expression="250*2"),
                                  {"reply": "Total: 500 [1]", "input_tokens": 4, "output_tokens": 2},
                                  {"reply": "[true]", "input_tokens": 3, "output_tokens": 1}]
        data = self.a.post("/chats/0/send", headers={"Accept": "application/json"},
                           data={"mode": "agent", "content": "Find tuition in my file then double it"},
                           files={"file": ("fees.txt", b"Tuition is 250 per term.")}).json()
        self.assertEqual(data["tools"], ["Document search", "Calculator"])
        self.assertEqual(data["sources"][0]["filename"], "fees.txt")
        self.assertEqual(data["response_mode"], "agent")
        self.assertIn("fees.txt", data["reply"])
        tool = self.model.call_args_list[-2].kwargs["history"][-1]
        self.assertEqual(tool["content"], "500")
        self.assertEqual(tool["tool_call_id"], "calculate")
        self.assertIn("Total: 500", data["reply"])
        self.assertIn("250*2", self.context()[-1])
        with self.session() as db:
            log = db.query(main.RequestLog).one()
            self.assertEqual((log.input_tokens, log.output_tokens), (11, 9))
        self.model.side_effect = None
        self.a.post(f"/chats/{data['chat_id']}/regenerate", follow_redirects=False)
        self.assertTrue(self.model.call_args.kwargs["tools"])
        self.model.side_effect = [call("list_documents"), self.model.return_value]
        self.send(self.b, "List files", data["chat_id"], "agent")
        self.assertEqual(self.context()[-1], "[]")

    @patch("app.agent_service.urllib.request.urlopen")
    def test_ticket_requires_user_command(self, post):
        self.model.return_value["reply"] = '{"tool":"create_ticket","arg":"untrusted"}'
        self.send(self.a, "Help", mode="agent")
        post.assert_not_called()
        post.return_value = BytesIO(b'{"status":"created","ticket_id":12}')
        chat = self.send(self.a, "/ticket Login failed", mode="agent")
        self.assertIn("#12", self.a.get(f"/?chat_id={chat}").text)
        self.a.post(f"/chats/{chat}/regenerate", follow_redirects=False)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0].data, b"Login failed")

    def test_response_mode_regeneration(self):
        result = self.a.post("/chats/0/send", headers={"Accept": "application/json"},
                             data={"content": "Explain Python", "response_mode": "learning"}).json()
        self.assertEqual(result["response_mode"], "learning")
        self.a.post(f"/chats/{result['chat_id']}/regenerate", follow_redirects=False)
        self.assertEqual(self.model.call_args.kwargs["response_mode"], "learning")
        self.assertIn('class="mode-badge">Learning', self.a.get("/").text)

    def test_mode_cache_isolation(self):
        def ask(mode):
            return self.a.post("/api/ask", json={"question": "Explain Python", "response_mode": mode})
        self.assertFalse(ask("coding").json()["cached"])
        self.assertFalse(ask("learning").json()["cached"])
        self.assertTrue(ask("coding").json()["cached"])
        self.assertEqual(ask("invalid").status_code, 422)

    def test_auto_document(self):
        self.send(self.a, "Summarize my PDF")
        self.model.assert_not_called()

    def test_api_cache(self):
        def ask(client, question="A", **options):
            return client.post("/api/ask", json={"question": question, **options}).json()["cached"]
        self.assertFalse(ask(self.a))
        self.assertTrue(ask(self.a))
        self.assertFalse(ask(self.b))
        self.assertFalse(ask(self.a, "a"))
        self.assertFalse(ask(self.a, temperature=0))
        self.assertFalse(ask(self.a, max_new_tokens=10))

    def test_legacy_cookie_cannot_share_session(self):
        for client in (self.a, self.b):
            client.cookies.set(main.SESSION_COOKIE, "default")
            response = client.post("/api/ask", json={"question": "Hello"})
            self.assertFalse(response.json()["cached"])

    def test_profile_across_chats(self):
        profile = {"enabled": True, "name": "Mira", "goals": "Learn Python"}
        self.assertEqual(self.a.put("/api/memory", json=profile).status_code, 204)
        self.assertEqual(self.a.get("/api/memory").json()["name"], "Mira")
        self.assertFalse(self.b.get("/api/memory").json()["enabled"])
        self.b.delete("/api/memory")
        first = self.send(self.a, "Hello")
        second = self.send(self.a, "What should I study?")
        self.assertNotEqual(first, second)
        self.assertEqual(self.model.call_args.kwargs["profile"]["goals"], "Learn Python")
        self.a.post(f"/chats/{second}/regenerate", follow_redirects=False)
        self.assertEqual(self.model.call_args.kwargs["profile"]["name"], "Mira")
        self.send(self.b, "Hello")
        self.assertEqual(self.model.call_args.kwargs["profile"], {})
        self.a.put("/api/memory", json=dict(profile, enabled=False))
        self.send(self.a, "Hello")
        self.assertEqual(self.model.call_args.kwargs["profile"], {})
        self.assertEqual(self.a.get("/api/memory").json()["name"], "Mira")
        self.a.delete("/api/memory")
        self.assertEqual(self.a.get("/api/memory").json()["name"], "")
        self.assertEqual(self.a.put("/api/memory", json={"notes": "x"*1201}).status_code, 422)

    def test_optional_recall_and_preferences(self):
        fact = "My Atlas project uses SQLite."
        source = self.send(self.a, fact)
        self.send(self.b, "My Atlas uses Redis.")
        self.send(self.a, "Atlas password is private")
        prefs = dict(enabled=True, learning_level="beginner", programming_language="Java", answer_length="short")
        self.assertEqual(self.a.put("/api/memory", json=prefs).status_code, 204)
        self.send(self.a, "Describe Atlas", source)
        self.assertEqual(self.model.call_args.kwargs["profile"], {k:v for k,v in prefs.items() if k != "enabled"})
        self.a.put("/api/memory", json=dict(prefs, recall=True))
        self.assertTrue(self.a.get("/api/memory").json()["recall"])
        self.send(self.a, "Explain Atlas", source)
        self.assertNotIn("earlier_user_messages", self.model.call_args.kwargs["profile"])
        with patch.object(main.llm_service, "stream_reply", return_value=self.model.return_value) as stream:
            response = self.a.post("/chats/0/send", headers={"Accept": "application/x-ndjson"},
                                   data={"content": "Which database powers Atlas?", "response_mode": "general"})
            data = json.loads(response.text)["done"]
            self.assertEqual(data["recalled"], 3)
            self.assertEqual(set(stream.call_args.kwargs["profile"]["earlier_user_messages"]),
                             {fact, "Describe Atlas", "Explain Atlas"})
        self.a.post(f"/chats/{source}/delete", follow_redirects=False)
        self.send(self.a, "Describe Atlas again", data["chat_id"])
        self.assertNotIn("earlier_user_messages", self.model.call_args.kwargs["profile"])
        self.a.put("/api/memory", json=dict(prefs, enabled=False, recall=True))
        self.send(self.a, "Atlas")
        self.assertEqual(self.model.call_args.kwargs["profile"], {})
        self.a.delete("/api/memory")
        self.assertFalse(self.a.get("/api/memory").json()["recall"])
        self.assertEqual(self.a.get("/api/memory").json()["programming_language"], "")

    def test_generation_overrides_and_cache(self):
        self.a.put("/api/memory", json={"enabled": True, "answer_length": "short"})
        chat = self.send(self.a, "Explain gravity")
        self.assertEqual(self.model.call_args.kwargs["max_new_tokens"], 512)
        self.a.post(f"/chats/{chat}/regenerate", data={"temperature": "0"}, follow_redirects=False)
        self.assertEqual(self.model.call_args.kwargs["temperature"], 0)
        self.assertEqual(self.model.call_args.kwargs["max_new_tokens"], 512)
        self.a.delete("/api/memory")
        query = {"question": "Write a poem", "top_p": .8}
        self.a.post("/api/ask", json=query)
        self.assertEqual(self.model.call_args.kwargs["temperature"], .8)
        self.assertTrue(self.a.post("/api/ask", json=query).json()["cached"])
        self.assertFalse(self.a.post("/api/ask", json=dict(query, top_p=.9)).json()["cached"])
        self.assertEqual(self.a.post("/api/ask", json=dict(query, temperature=3)).status_code, 422)

    def test_profile_cache_and_search(self):
        def ask():
            return self.a.post("/api/ask", json={"question": "Hi"}).json()
        ask()
        self.a.put("/api/memory", json={"enabled": True, "notes": "private"})
        self.assertFalse(ask()["cached"])
        self.assertEqual(self.model.call_args.kwargs["profile"], {"notes": "private"})
        with patch("app.main.answer_web", return_value={"reply": "ok", "sources": []}) as web:
            self.a.post("/api/ask", json={"question": "news", "response_mode": "web"})
            self.assertNotIn("private", str(web.call_args))
        self.a.delete("/api/memory")
        self.assertTrue(ask()["cached"])

    def test_private_usage_and_windows(self):
        from datetime import datetime, timedelta, timezone
        self.send(self.a, "private question")
        self.send(self.b, "another question")
        sid = self.a.cookies.get(main.SESSION_COOKIE)
        with self.session() as db:
            db.add(main.RequestLog(mode="chat", prompt="legacy", input_tokens=99))
            db.add(main.RequestLog(owner=main.request_owner(sid), mode="agent", prompt="older",
                                   created_at=datetime.now(timezone.utc) - timedelta(days=10),
                                   input_tokens=5, output_tokens=8))
            db.commit()
        week = self.a.get("/api/usage")
        self.assertIn("no-store", week.headers["cache-control"])
        self.assertNotIn("private question", week.text)
        self.assertNotIn(sid, week.text)
        self.assertEqual(week.json()["input_tokens"], 1)
        self.assertEqual(week.json()["modes"], {"chat": 1})
        self.assertEqual(len(week.json()["daily"]), 7)
        self.assertEqual(week.json()["rate"]["used"], 2)
        month = self.a.get("/api/usage?days=30").json()
        self.assertEqual(month["replies"], 2)
        self.assertEqual(month["output_tokens"], 9)
        self.assertEqual(sum(month["daily"].values()), 2)
        self.assertEqual(month["rate"], week.json()["rate"])
        self.assertEqual(self.b.get("/api/usage?days=30").json()["replies"], 1)
        self.assertEqual(self.a.get("/api/usage?days=365").status_code, 422)

    def test_download_isolation(self):
        chat = self.send(self.a, "Write notes")
        path = f"/chats/{chat}/task"
        question = "Save these notes as PDF"
        self.assertEqual(self.b.post(path, data={"content": question}).status_code, 404)
        self.assertEqual(self.a.post(path, data={"content": question}).json()["format"], "pdf")
        self.send(self.a, question, chat)
        doc = self.a.get("/library").json()["documents"][0]
        url = f"/files/{doc['download']}"
        self.assertTrue(self.a.get(url).content.startswith(b"%PDF"))
        self.assertEqual(self.b.get(url).status_code, 404)
        self.assertIn(url, self.a.get("/").text)
        self.a.post(f"/chats/{chat}/delete", follow_redirects=False)
        self.assertEqual(self.a.get(url).status_code, 404)

    def test_empty_dashboard(self):
        data = self.a.get("/api/usage").json()
        self.assertEqual(data["replies"], 0)
        self.assertIsNone(data["average_ms"])
        self.assertEqual(data["rate"]["used"], 0)

    def test_long_chat(self):
        messages = [SimpleNamespace(role=role, content=f"turn {n}: " + "x" * 400)
                    for n in range(50) for role in ("user", "assistant")]
        history = build_history(messages)
        self.assertLessEqual(len(history), 12)
        self.assertIn("turn 0:", history[0]["content"])
        self.assertEqual(history[-1]["content"], messages[-1].content)
        self.assertLess(sum(len(m["content"]) for m in history), 14000)
        self.assertNotIn("Earlier", messages[0].content)

    def test_cache_eviction(self):
        cache = ResponseCache(capacity=1)
        key = ("session", "A", 0.7, 100)
        with patch("app.ops_service.time.monotonic", return_value=1) as clock:
            cache.set(key, {})
            clock.return_value = 302
            self.assertIsNone(cache.get(key))
            cache.set(key, {})
            cache.set(("session", "B", 0.7, 100), {})
            self.assertIsNone(cache.get(key))
