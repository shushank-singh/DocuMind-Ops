import io
import unittest
from unittest.mock import Mock

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from app.tasks import task_for, refine_style
from app.exports import build_file


class TaskTests(unittest.TestCase):
    def test_routing(self):
        for question, task in [
            ("Write a Python quiz", "coding"), ("Teach me Python", "learning"),
            ("Write Python code to create a PDF", "coding"),
            ("Create a weather app", "coding"), ("What happened in India today?", "web"),
            ("How many parameters does GPT-4 have?", "web"),
            ("Compare Gemini and Claude pricing", "web"),
            ("What is the current exchange rate?", "web"),
            ("Write Python code to set GPT parameters", "coding"),
            ("How many parameters does this uploaded PDF mention?", "rag"),
            ("Explain this uploaded PDF", "rag"), ("Compare these PDFs and calculate the total", "agent"),
            ("Generate an image of a tree", "image"), ("Write a professional email", "creative"),
            ("Solve 25 * 45 + 100", "math"), ("Prepare me for an ML interview", "interview"),
            ("Hello", "general"), ("How do I create a PDF?", "general"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(task_for(question)[0], task)
        self.assertEqual(task_for("Explain page 5", has_files=True)[0], "rag")
        self.assertEqual(task_for("Make it snowy", previous=Mock(image=True))[0], "variation")
        self.assertEqual(task_for("Summarize it", attached=True)[0], "rag")

    def test_ambiguous_classification_cannot_run_tools(self):
        model = Mock()
        model.generate_reply.return_value = {"reply": "web"}
        self.assertEqual(refine_style(model, "Help me with my application"), "general")
        model.generate_reply.return_value = {"reply": "creative"}
        self.assertEqual(refine_style(model, "Help me with my application"), "creative")

    def test_export_formats(self):
        for prompt, ext in [("Save this Python code", "py"), ("Save this as a Word doc", "docx"),
                            ("Generate a PDF of these notes", "pdf"), ("Make my resume", "docx"),
                            ("Create a presentation on AI", "pptx"), ("Create an expense tracker", "xlsx"),
                            ("Save this Python code as a .py file", "py"), ("Generate a CSV dataset", "csv")]:
            self.assertEqual(task_for(prompt), ("export", ext))
        def data(kind, text="Hello"):
            return io.BytesIO(build_file(kind, text))
        self.assertIn("Hello", PdfReader(data("pdf")).pages[0].extract_text())
        self.assertEqual(Document(data("docx")).paragraphs[0].text, "Hello")
        self.assertEqual(len(Presentation(data("pptx", "First\nItem\n---\nSecond\nItem")).slides), 2)
        sheet = load_workbook(data("xlsx", "Name,Price\nThing,=1+1")).active
        self.assertNotEqual(sheet["B2"].data_type, "f")
        self.assertIn("'=1+1", build_file("csv", "Thing,=1+1").decode())
        self.assertEqual(build_file("py", "print(42)"), b"print(42)")
