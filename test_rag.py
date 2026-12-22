import io
import json
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, Conversation, DocumentChunk, RagTurn, get_db
from app.document_answers import MISSING, UNVERIFIED
from app.ops_service import RateLimiter
from app.rag_service import RAGService, chunk_text


def sample_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=360, height=360)
    page = writer.add_blank_page(width=360, height=360)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 200 Td (Pickup is Tuesday.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class DocumentTests(unittest.TestCase):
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
        self.service = RAGService(semantic=False)
        self.enterContext(patch.multiple(main, rag_service=self.service, rate_limiter=RateLimiter()))
        self.model = self.enterContext(patch.object(main.llm_service, "generate_reply"))
        self.model.return_value = {"reply": "{}", "input_tokens": 1, "output_tokens": 1}
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        location = self.client.post("/chats/new", follow_redirects=False).headers["location"]
        self.chat = int(location.split("=")[-1])

    def ask(self, question, files=()):
        return self.client.post(f"/chats/{self.chat}/send", data={"mode": "rag", "content": question},
                                files=[("file", f) for f in files], headers={"Accept": "application/json"})

    def test_compare_and_persist(self):
        def review(history, **kwargs):
            if history[-1]["content"].startswith("Check each statement"):
                return {"reply": "[true, true]"}
            return self.model.return_value.copy()
        self.model.side_effect = review
        self.model.return_value["reply"] = json.dumps({
            "answer": "Monday [1] and Tuesday [2].",
            "evidence": [{"id": 1, "quote": "Pickup is Monday"}, {"id": 2, "quote": "Pickup is Tuesday"}],
        })
        files = [("first.md", b"Pickup is Monday."), ("second.pdf", sample_pdf())]
        result = self.ask("Compare both pickup days", files).json()
        self.assertIn("page 2", result["reply"])
        self.assertIn("passage 1", result["reply"])
        self.assertEqual(len(result["sources"]), 2)
        with self.session() as db:
            hits = RAGService(semantic=False).search(db, self.chat, "Tuesday")
            self.assertEqual(hits[0]["page"], 2)
            self.assertEqual(hits[0]["source"], "second.pdf")
        self.assertEqual(self.ask("Compare both pickup days", files).json()["documents"],
                         ["first.md", "second.pdf"])
        page = self.client.get("/").text
        self.assertIn("second.pdf", page)
        self.assertIn("2 files ready", page)
        self.client.post(f"/chats/{self.chat}/regenerate", follow_redirects=False)
        self.assertIn("Pickup is Tuesday", self.model.call_args.kwargs["history"][-1]["content"])
        self.client.post(f"/chats/{self.chat}/delete", follow_redirects=False)
        with self.session() as db:
            self.assertEqual(db.query(DocumentChunk).count(), 0)
            self.assertEqual(db.query(RagTurn).count(), 0)

    def test_malformed_or_missing_evidence(self):
        self.assertIn("Upload", self.ask("What is pickup?").json()["reply"])
        self.assertEqual(self.ask("What is the fee?", [("a.txt", b"Pickup Monday")]).json()["reply"], MISSING)
        self.model.assert_not_called()
        for ref, quote in [(1, "Pickup Friday"), (2, "Pickup Monday")]:
            self.model.return_value["reply"] = json.dumps({
                "answer": f"Friday [{ref}]", "evidence": [{"id": ref, "quote": quote}]})
            self.assertEqual(self.ask("Pickup?").json()["reply"], UNVERIFIED)

    def test_genuine_quote_with_wrong_claim(self):
        self.model.return_value["reply"] = json.dumps({
            "answer": "Pickup is Friday [1].", "evidence": [{"id": 1, "quote": "Pickup is Monday"}]})
        result = self.ask("Pickup?", [("schedule.txt", b"Pickup is Monday.")]).json()
        self.assertEqual(result["reply"], UNVERIFIED)
        self.assertFalse(result["sources"])
        self.model.return_value["reply"] = "- Pickup is Friday [1]."
        result = self.ask("Summarize this document").json()
        self.assertNotIn("Friday", result["reply"])
        self.assertIn("Monday", result["reply"])

    def test_single_pdf_summary_and_receipt(self):
        receipt = self.ask("i share file", [("note.pdf", sample_pdf())]).json()
        self.assertIn("one document", receipt["reply"])
        self.model.assert_not_called()
        self.model.return_value["reply"] = "- Pickup is Tuesday [1]."
        result = self.ask("Summarize both documents in simple language.").json()
        self.assertIn("one document", result["reply"])
        self.assertIn("Pickup is Tuesday", result["reply"])
        self.assertEqual(result["sources"][0]["page"], 2)
        self.model.return_value["reply"] = "Incorrect answer [99]"
        fallback = self.ask("Summarize this PDF").json()
        self.assertNotIn("Incorrect answer", fallback["reply"])
        self.assertIn("Pickup is Tuesday", fallback["reply"])

    def test_inventory_and_session_scoped_removal(self):
        def upload(name, content):
            return self.client.post("/documents/upload", data={"chat_id": self.chat},
                                    headers={"Accept": "application/json"}, files={"file": (name, content)})

        first = upload("pickup.md", b"Pickup Monday").json()
        doc = first["documents"][0]
        self.assertEqual((doc["name"], doc["passages"]), ("pickup.md", 1))
        duplicate = upload("copy.txt", b"Pickup Monday").json()
        self.assertEqual(duplicate["duplicates"], ["copy.txt"])
        self.assertEqual(duplicate["documents"], first["documents"])
        self.assertIn("bad.txt", upload("bad.txt", b" ").json()["detail"])
        second = upload("other.txt", b"Train timetable").json()["documents"][1]
        url = f"/chats/{self.chat}/documents/{doc['id']}"
        other = TestClient(main.app)
        self.addCleanup(other.close)
        self.assertEqual(other.delete(url).status_code, 404)
        self.assertEqual(self.client.delete(f"/chats/0/documents/{doc['id']}").status_code, 404)
        self.assertEqual(self.client.delete(url).json()["documents"], [second])
        self.assertEqual(self.client.delete(url).status_code, 404)
        with self.session() as db:
            self.assertEqual(db.query(DocumentChunk).count(), 1)
            self.assertFalse(self.service.search(db, self.chat, "pickup"))

    def test_atomic_upload(self):
        for bad in [("empty.txt", b" "), ("bad.exe", b"bad"), ("bad.pdf", b"broken")]:
            response = self.ask("Summary", [("a.md", b"Valid note"), bad])
            self.assertEqual(response.status_code, 422)
            with self.session() as db:
                self.assertFalse(self.service.filenames(db, self.chat))

    def test_semantic_only_and_lexical_fallback(self):
        with self.session() as db:
            self.service.model = "test"
            with patch.object(self.service, "encode", return_value=np.array([[1, 0]], dtype="<f4")):
                self.service.add_document(db, self.chat, "demo.txt", b"Automobile repair")
                self.assertTrue(self.service.search(db, self.chat, "fix car"))
            self.assertFalse(self.service.search(db, self.chat, "fix car"))
            self.assertTrue(self.service.search(db, self.chat, "repair"))

    def test_rerank_shortlist_and_baseline(self):
        service = self.service
        service.reranking = True
        with self.session() as db:
            for index in range(23):
                service.add_document(db, self.chat, f"{index}.txt", f"Pickup day {index}".encode())
            service.neural = True
            service.reranker = Mock()
            service.reranker.predict.return_value = np.arange(20)
            self.assertEqual(service.search(db, self.chat, "pickup", 1, rerank=False)[0]["source"], "0.txt")
            result = service.search(db, self.chat, "pickup", 1)
            self.assertEqual(result[0]["source"], "19.txt")
            self.assertEqual(len(service.reranker.predict.call_args.args[0]), 20)
            self.assertEqual(len(result), 1)

    def test_reranker_failure_uses_proximity(self):
        service = self.service
        service.neural = True
        service.reranker = Mock()
        service.reranker.predict.side_effect = RuntimeError("offline")
        hits = [{"text": "window for a return", "score": 1.1},
                {"text": "return window", "score": 1.0}]
        self.assertEqual(service.rerank("return window", hits)[0]["text"], "return window")
        self.assertFalse(service.neural)

    def test_comparison_preserves_file_coverage(self):
        service = self.service
        service.reranking = True
        with self.session() as db:
            service.add_document(db, self.chat, "a.txt", b"pickup " * 3000)
            service.add_document(db, self.chat, "b.txt", b"Delivery only.")
            hits = service.search(db, self.chat, "Compare both pickup schedules", 2)
            self.assertEqual({h["source"] for h in hits}, {"a.txt", "b.txt"})

    def test_chunking(self):
        self.assertEqual(next(chunk_text("Intro paragraph\n\nSecond section", 22, 3)), "Intro paragraph")
        chunks = list(chunk_text("An example sentence. " * 100))
        self.assertTrue(all(len(c) <= 850 and c.endswith(".") for c in chunks))
        self.assertEqual(list(chunk_text("short")), ["short"])

    def test_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            url = f"sqlite:///{directory}/test.db"
            engine = create_engine(url)
            Base.metadata.create_all(engine)
            with sessionmaker(bind=engine)() as db:
                chat = Conversation(session_id="restart")
                db.add(chat)
                db.flush()
                chat_id = chat.id
                self.service.add_document(db, chat_id, "schedule.txt", b"Pickup Monday")
                db.commit()
            engine.dispose()
            reopened = create_engine(url)
            try:
                with sessionmaker(bind=reopened)() as db:
                    hits = RAGService(semantic=False).search(db, chat_id, "pickup")
                    self.assertEqual(hits[0]["text"], "Pickup Monday")
            finally:
                reopened.dispose()
