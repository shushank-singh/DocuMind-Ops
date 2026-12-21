import io
import unittest
import urllib.error
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base, GeneratedImage, get_db
from app.image_service import enhance_prompt, is_image_request
from app.ops_service import RateLimiter


def sample(color="green"):
    stream = io.BytesIO()
    Image.new("RGB", (320, 320), color).save(stream, format="PNG")
    stream.seek(0)
    return stream


class ImageTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)

        def db():
            with self.session() as connection:
                yield connection

        self.enterContext(patch.dict(main.app.dependency_overrides, {get_db: db}))
        self.enterContext(patch.object(main, "rate_limiter", RateLimiter()))
        self.enterContext(patch.dict("os.environ", {"HF_TOKEN": "", "POLLINATIONS_API_KEY": ""}))
        self.provider = self.enterContext(patch("app.image_service.urllib.request.urlopen"))
        self.provider.return_value = sample()
        self.model = self.enterContext(patch.object(main.llm_service, "generate_reply"))
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def send(self, text="Red bicycle", **settings):
        return self.client.post("/chats/0/send", headers={"Accept": "application/json"},
                                data={"mode": "image", "content": text, **settings})

    def test_intent(self):
        for text in ("Draw a cat", "Create an image of a sailboat", "Please generate a logo"):
            self.assertTrue(is_image_request(text))
        for text in ("Explain image generation", "Write an image prompt", "Create an image classifier"):
            self.assertFalse(is_image_request(text))
        self.assertIn("watercolor", enhance_prompt("Draw a cat", "Watercolor", "1:1"))

    def test_save_reload_download_and_delete(self):
        result = self.send(image_ratio="16:9", image_style="Watercolor").json()
        self.model.assert_not_called()
        image = result["image"]
        self.assertIn("watercolor", image["prompt"])
        self.assertIn(image["url"], self.client.get("/").text)
        response = self.client.get(image["url"] + "&download=true")
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertEqual(Image.open(io.BytesIO(response.content)).size, (1344, 756))
        self.client.post(f"/chats/{result['chat_id']}/delete", follow_redirects=False)
        self.assertEqual(self.client.get(image["url"]).status_code, 404)
        with self.session() as db:
            self.assertEqual(db.query(GeneratedImage).count(), 0)

    def test_gallery_metadata_and_private_thumbnails(self):
        result = self.send("Draw a red bicycle", image_style="Watercolor", image_ratio="16:9").json()
        image = result["image"]
        entry = self.client.get("/library").json()["images"][0]
        self.assertEqual(entry["subject"], "red bicycle")
        self.assertEqual(entry["message"], image["id"])
        self.assertEqual(entry["chat"], result["chat_id"])
        self.assertEqual(enhance_prompt(entry["subject"], entry["style"], entry["ratio"]), image["prompt"])
        url = image["url"] + "&preview=true"
        preview = self.client.get(url)
        self.assertEqual(preview.headers["cache-control"], "private, no-store")
        self.assertEqual(Image.open(io.BytesIO(preview.content)).size, (384, 216))
        full = self.client.get(url + "&download=true")
        self.assertEqual(Image.open(io.BytesIO(full.content)).size, (1344, 756))
        other = TestClient(main.app)
        self.addCleanup(other.close)
        self.assertEqual(other.get(url).status_code, 404)
        self.assertEqual(other.get("/library").json()["images"], [])

    def test_private_and_regenerate(self):
        image = self.send("Draw a cat", mode="chat").json()["image"]
        path = f"/images/{image['id']}/regenerate"
        other = TestClient(main.app)
        self.addCleanup(other.close)
        self.assertEqual(other.get(image["url"]).status_code, 404)
        self.assertEqual(other.post(path).status_code, 404)
        before = self.client.get(image["url"]).content
        self.provider.side_effect = TimeoutError()
        self.assertEqual(self.client.post(path).status_code, 503)
        self.assertEqual(self.client.get(image["url"]).content, before)
        self.provider.side_effect = None
        self.provider.return_value = sample("red")
        new = self.client.post(path).json()["url"]
        self.assertNotEqual(new, image["url"])
        self.assertNotEqual(self.client.get(new).content, before)

    def test_settings_and_invalid_response(self):
        self.assertEqual(self.send(image_ratio="0:0").status_code, 422)
        self.assertEqual(self.send(image_style="bogus").status_code, 422)
        self.provider.assert_not_called()
        self.provider.return_value = io.BytesIO(b"<html>error</html>")
        self.assertEqual(self.send().status_code, 503)

    def test_fallback(self):
        with patch.dict("os.environ", {"HF_TOKEN": "test"}):
            self.provider.side_effect = [TimeoutError(), sample()]
            self.assertEqual(self.send().status_code, 200)
            self.assertEqual(self.provider.call_count, 2)
            request = self.provider.call_args.args[0]
            self.assertNotIn("Authorization", request.headers)

    def test_api(self):
        result = self.client.post("/api/ask", json={"question": "Draw a red kite"}).json()
        self.assertIn("data:image/jpeg;base64,", result["reply"])
        self.model.assert_not_called()

    def test_authenticated_provider(self):
        with patch.dict("os.environ", {"POLLINATIONS_API_KEY": "test-key"}):
            self.assertEqual(self.send().status_code, 200)
            request = self.provider.call_args.args[0]
            self.assertEqual(request.host, "gen.pollinations.ai")
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            self.assertNotIn("test-key", request.full_url)

    def test_denied_public_request(self):
        self.provider.side_effect = urllib.error.HTTPError("url", 403, "Denied", {}, None)
        response = self.send()
        self.assertEqual(response.status_code, 503)
        self.assertIn("POLLINATIONS_API_KEY", response.json()["detail"])
