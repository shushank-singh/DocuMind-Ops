import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, ChatPin, Document, GeneratedImage, Message, get_db


class SidebarTests(unittest.TestCase):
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
        self.a, self.b = TestClient(main.app), TestClient(main.app)
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        location = self.a.post("/chats/new", follow_redirects=False).headers["location"]
        self.chat = int(location.split("=")[-1])
        self.path = f"/chats/{self.chat}/manage"

    def test_manage(self):
        self.assertEqual(self.a.post(self.path, data={"action": "rename", "title": "  "}).status_code, 422)
        title = "Math & Physics"
        result = self.a.post(self.path, data={"action": "rename", "title": title}).json()
        self.assertEqual(result["title"], title)
        for _ in range(2):
            self.assertTrue(self.a.post(self.path, data={"action": "pin"}).json()["pinned"])
        page = self.a.get("/").text
        self.assertIn('data-pinned="true"', page)
        self.assertIn("Math &amp; Physics", page)
        self.assertFalse(self.a.post(self.path, data={"action": "unpin"}).json()["pinned"])
        self.assertIn('data-pinned="false"', self.a.get("/").text)

    def test_ownership_and_cleanup(self):
        self.a.post(self.path, data={"action": "pin"})
        for action in ["unpin", "rename", "pin"]:
            response = self.b.post(self.path, data={"action": action, "title": "Other"})
            self.assertEqual(response.status_code, 404)
        path = f"/chats/{self.chat}/delete"
        headers = {"Accept": "application/json"}
        self.assertEqual(self.b.post(path, headers=headers).status_code, 404)
        with self.session() as db:
            self.assertEqual(db.query(ChatPin).count(), 1)
        self.assertEqual(self.a.post(path, headers=headers).json()["deleted"], self.chat)
        with self.session() as db:
            self.assertEqual(db.query(ChatPin).count(), 0)

    def test_private_libraries(self):
        with self.session() as db:
            db.add(Document(conversation_id=self.chat, filename="lesson.pdf", digest="sample"))
            db.add(Message(conversation_id=self.chat, role="assistant", content="Image",
                           image=GeneratedImage(prompt="sky", style="Auto", ratio="1:1", seed=1, content=b"jpg")))
            db.commit()
        items = self.a.get("/library").json()
        self.assertEqual(items["documents"][0]["name"], "lesson.pdf")
        self.assertEqual(items["images"][0]["chat"], self.chat)
        self.assertEqual(self.b.get("/library").json(), {"images": [], "documents": []})
