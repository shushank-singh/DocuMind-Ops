import io
import json
import threading
import unittest
from email.message import Message as Headers
from unittest.mock import patch
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, Message, RequestLog, get_db
from app.llm_service import LLMService, read_cloud_stream
from app.ops_service import RateLimiter


class LimitTests(unittest.TestCase):
    def test_window(self):
        limiter = RateLimiter()
        with patch("app.ops_service.time.time", return_value=100) as clock:
            self.assertTrue(all(limiter.allow("a") for _ in range(100)))
            self.assertFalse(limiter.allow("a"))
            self.assertTrue(limiter.allow("b"))
            clock.return_value = 161
            self.assertTrue(limiter.allow("a"))

    @patch("app.llm_service.CLOUD_API_URL", "https://api.groq.com/openai/v1/chat/completions")
    @patch("urllib.request.urlopen")
    def test_fallback(self, request):
        model = LLMService()
        model._cloud_model = "qwen/qwen3.8-27b"
        args = ("test", [], 0.5, 0.9, 256)
        def error(code):
            return HTTPError("https://api.groq.com/", code, "test", {}, io.BytesIO())

        request.side_effect = [error(429), io.BytesIO(b'{"choices":[{"message":{"content":"OK"}}]}'),
                               error(429), error(429), error(401)]
        self.assertEqual(model._generate_cloud(*args, math_plan=True)["reply"], "OK")
        with self.assertRaisesRegex(RuntimeError, "Cloud API 429"):
            model._generate_cloud(*args)
        with self.assertRaisesRegex(RuntimeError, "Cloud API 401"):
            model._generate_cloud(*args)
        bodies = [json.loads(call.args[0].data) for call in request.call_args_list]
        self.assertNotIn("reasoning_effort", bodies[1])
        self.assertEqual([b["model"] for b in bodies],
                         ["qwen/qwen3.8-27b", "openai/gpt-oss-120b"] * 2 + ["qwen/qwen3.8-27b"])


class StreamingTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)

        def db():
            with self.session() as session:
                yield session

        self.enterContext(patch.dict(main.app.dependency_overrides, {get_db: db}))
        self.enterContext(patch.object(main, "rate_limiter", RateLimiter()))
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def ask(self, content="Explain light"):
        return self.client.post("/chats/0/send", data={"content": content},
                                headers={"Accept": "application/x-ndjson, application/json"})

    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_test"})
    @patch("app.llm_service.CLOUD_MODEL", "qwen/qwen3.8-27b")
    @patch("app.llm_service.CLOUD_API_URL", "https://api.groq.com/openai/v1/chat/completions")
    @patch("urllib.request.urlopen")
    def test_composer_model_is_request_scoped(self, request):
        def send(model, accept):
            return self.client.post("/chats/0/send", data={"content": "Hi", "chat_model": model},
                                    headers={"Accept": accept})
        self.assertEqual(send("arbitrary", "application/json").status_code, 422)
        request.assert_not_called()
        def reply():
            body = io.BytesIO(b'{"choices":[{"message":{"content":"OK"}}]}')
            body.headers = Headers()
            return body
        request.side_effect = [reply(), reply(), reply()]
        with patch.object(main.llm_service, "_cloud_model", "qwen/qwen3.8-27b"):
            alternate = "openai/gpt-oss-120b"
            self.assertEqual(send(alternate, "application/json").json()["reply"], "OK")
            self.assertIn("OK", send(alternate, "application/x-ndjson, application/json").text)
            self.assertEqual(send("", "application/json").json()["reply"], "OK")
        self.assertEqual([json.loads(call.args[0].data)["model"] for call in request.call_args_list],
                         [alternate, alternate, "qwen/qwen3.8-27b"])

    def test_stream_and_save(self):
        self.client.put("/api/memory", json={"enabled": True, "preferences": "Use short examples"})
        chunks = ["Light ", "travels.\n", "💡"]
        events = [{"choices": [{"delta": {"content": text}}]} for text in chunks]
        events.append({"choices": [], "x_groq": {"usage": {"completion_tokens": 4}}})
        raw = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n"
        provider = io.BytesIO(raw.encode())
        provider.headers = Headers()
        provider.headers["Content-Type"] = "text/event-stream; charset=utf-8"
        with patch.dict("os.environ", {"GROQ_API_KEY": "gsk_test"}), \
                patch.object(main.llm_service, "_cloud_model", "mock"), \
                patch("urllib.request.urlopen", return_value=provider) as call:
            response = self.ask()
        self.assertTrue(json.loads(call.call_args.args[0].data)["stream"])
        prompt = json.loads(call.call_args.args[0].data)["messages"][-1]
        self.assertEqual(prompt["role"], "user")
        self.assertIn("Use short examples", prompt["content"])
        self.assertTrue(prompt["content"].endswith("Explain light"))
        self.assertIn("Teach the idea", json.loads(call.call_args.args[0].data)["messages"][0]["content"])
        records = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual([r["delta"] for r in records[:-1]], chunks)
        self.assertEqual(records[-1]["done"]["reply"], "".join(chunks))
        self.assertEqual(records[-1]["done"]["response_mode"], "learning")
        sent = json.loads(call.call_args.args[0].data)
        settings = records[-1]["done"]["generation"]
        self.assertEqual(settings, dict(temperature=.3, top_p=.9, max_new_tokens=2048))
        self.assertEqual(settings, dict(temperature=sent["temperature"], top_p=sent["top_p"],
                                        max_new_tokens=sent["max_tokens"]))
        activity = self.client.get("/api/usage").json()
        self.assertEqual(activity["modes"], {"chat": 1})
        self.assertEqual(activity["output_tokens"], 4)
        self.assertIn("Light", self.client.get("/").text)
        with self.session() as db:
            self.assertEqual(db.query(Message).count(), 2)
            self.assertEqual(db.query(Message).filter_by(role="user").one().content, "Explain light")
            self.assertEqual(db.query(RequestLog).one().output_tokens, 4)

    def test_interrupted(self):
        def broken(history, emit, stopped, **options):
            emit("unfinished")
            raise RuntimeError("private provider details")

        with patch.object(main.llm_service, "stream_reply", broken):
            response = self.ask()
        self.assertIn("error", json.loads(response.text.splitlines()[-1]))
        self.assertNotIn("private provider details", response.text)
        with self.session() as db:
            self.assertFalse(db.query(Message).count())

    def test_cancel_or_missing_done(self):
        stopped = threading.Event()
        with self.assertRaises(RuntimeError):
            read_cloud_stream([], self.fail, stopped)
        stopped.set()
        self.assertIsNone(read_cloud_stream([b"data: {}"], self.fail, stopped))

    def test_calculator_still_returns_json(self):
        self.assertEqual(self.ask("2+2").json()["reply"], "4")
