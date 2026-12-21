"""Build private, downloadable files from plain text. Never run generated code."""
import csv
import io
import re
from xml.sax.saxutils import escape

from app.database import ChatFile

MEDIA = {
    "pdf": "application/pdf", "csv": "text/csv; charset=utf-8", "py": "text/plain; charset=utf-8",
    **{key: "application/vnd.openxmlformats-officedocument." + suffix for key, suffix in (
        ("xlsx", "spreadsheetml.sheet"), ("pptx", "presentationml.presentation"), ("docx", "wordprocessingml.document"))}
}


def build_file(kind, content):
    stream = io.BytesIO()
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", content.strip())
    if not text:
        raise ValueError("No content to save.")
    if kind == "py":
        return text.encode()
    if kind in ("csv", "xlsx"):
        rows = [[("'" + cell if cell.lstrip().startswith(("=", "+", "-", "@")) and
                  not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", cell) else cell)
                 for cell in row] for row in csv.reader(io.StringIO(text)) if row]
        if not rows or any(len(row) > 256 for row in rows):
            raise ValueError("Invalid table.")
        if kind == "csv":
            out = io.StringIO()
            csv.writer(out).writerows(rows)
            return out.getvalue().encode("utf-8-sig")
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        book = Workbook()
        sheet = book.active
        sheet.freeze_panes = "A2"
        for row in rows:
            sheet.append(row)
        for column in sheet.columns:
            first = column[0]
            first.font = Font(bold=True, color="FFFFFF")
            first.fill = PatternFill("solid", fgColor="4338A8")
            sheet.column_dimensions[first.column_letter].width = min(55, max(14, max(len(str(c.value)) for c in column)+3))
        book.save(stream)
    elif kind == "docx":
        from docx import Document
        doc = Document()
        for line in text.splitlines():
            if line.startswith("#"):
                doc.add_heading(line.lstrip("# "), level=1)
            else:
                doc.add_paragraph(line)
        doc.save(stream)
    elif kind == "pptx":
        from pptx import Presentation
        deck = Presentation()
        for part in re.split(r"(?m)^---\s*$", text):
            lines = [line.strip() for line in part.splitlines() if line.strip()]
            if not lines:
                continue
            slide = deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text = lines[0].lstrip("# ")
            slide.placeholders[1].text = "\n".join(s.lstrip("-* ") for s in lines[1:])
        if not len(deck.slides):
            raise ValueError("Empty presentation.")
        deck.save(stream)
    elif kind == "pdf":
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        styles = getSampleStyleSheet()
        blocks = [Paragraph(escape(line.lstrip("# ")), styles["Heading2" if line.startswith("#") else "BodyText"])
                  if line.strip() else Spacer(1, 10) for line in text.splitlines()]
        SimpleDocTemplate(stream).build(blocks)
    else:
        raise ValueError("Unsupported format.")
    return stream.getvalue()


def make_export(model, kind, question, history, max_new_tokens):
    previous = next((m["content"] for m in reversed(history) if m["role"] == "assistant"), "")
    reuse = previous and re.search(r"\b(?:this|these|that|above|previous|it|last answer)\b", question, re.I)
    text = ""
    result = {"input_tokens": 0, "output_tokens": 0}
    if reuse and kind in ("pdf", "docx"):
        text = previous
    elif reuse and kind == "py":
        match = re.search(r"\x60{3}(?:python|py)?\s*\n(.*?)\x60{3}", previous, re.S)
        if match:
            text = match[1]
    if not text:
        style = {"csv": "CSV with a header row. No formulas.", "xlsx": "CSV with a header row. No formulas.",
                 "py": "Python source code only, without fences.",
                 "pptx": "Slides separated by a line containing only ---. Start each slide with a short title, "
                         "then up to four short bullets, one per line."}.get(kind, "Plain text with # headings.")
        prompt = ("Write the actual file contents only. No preface or download links. "
                  "Use placeholders for missing personal details. Format: " + style + "\nRequest: " + question)
        result = model.generate_reply(history=[*history, {"role": "user", "content": prompt}],
                                      allow_math=False, max_new_tokens=max_new_tokens)
        text = re.sub(r"^\x60{3}\w*\s*\n|\n\x60{3}\s*$", "", result["reply"].strip())
    file = ChatFile(name="DocuMind." + kind, content=build_file(kind, text))
    result["reply"] = "Your file is ready." + (" Review the code before running it." if kind == "py" else "")
    return result, file
