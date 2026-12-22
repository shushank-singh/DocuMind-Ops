"""Persistent per-conversation retrieval with lexical and semantic ranking."""
import hashlib
import io
import logging
import math
import os
import re
import threading
from collections import Counter

import numpy as np
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.database import Document, DocumentChunk

MAX_BYTES = 10 * 1024 * 1024
MAX_CHUNKS = 500
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
STOP = set("a an the is are was were can could do does did of to for with how what when where who why "
           "which in on at by i me tell please from my this that it and or file files document documents "
           "uploaded attached according based about give show".split())


def terms(text):
    return [w for w in re.findall(r"\w+", text.casefold()) if w not in STOP]


def chunk_text(text: str, chunk_size=850, overlap=120):
    """Prefer complete sentences, then word boundaries, with bounded overlap."""
    if not 0 <= overlap < chunk_size:
        raise ValueError("Invalid chunk size or overlap.")
    # Keep paragraph and Markdown section breaks until a boundary is selected.
    text = re.sub(r"\n\s*\n|(?:\n(?=#{1,6}\s))", "\n\n", text.replace("\r\n", "\n"))
    text = "\n".join(" ".join(p.split()) for p in text.split("\n\n") if p.strip())
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            floor = start + max(chunk_size // 2, overlap + 1)
            boundary = text.rfind("\n", floor, end)
            if boundary < 0:
                boundary = max(text.rfind(x, floor, end) for x in (". ", "! ", "? "))
            if boundary < 0:
                boundary = text.rfind(" ", floor, end)
            if boundary >= floor:
                end = boundary + 1
        yield text[start:end].strip().replace("\n", " ")
        if end == len(text):
            break
        start = max(start + 1, end - overlap)
        if overlap and not text[start - 1].isspace():
            space = text.find(" ", start, end)
            if space >= 0:
                start = space + 1


def pages(name, raw):
    if name.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise ValueError("Encrypted PDF")
            for number, page in enumerate(reader.pages, 1):
                yield number, page.extract_text() or ""
        except Exception as exc:
            raise ValueError("Unable to read PDF. Use an unencrypted, text-based PDF.") from exc
    elif name.lower().endswith((".md", ".txt")):
        try:
            yield None, raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Save text documents as UTF-8.") from exc
    else:
        raise ValueError("Upload a PDF, TXT or Markdown document.")


def diverse_order(hits):
    """Reserve one place per file before filling remaining slots by score."""
    first, rest = {}, []
    for hit in hits:
        if hit["source"] in first:
            rest.append(hit)
        else:
            first[hit["source"]] = hit
    return [*first.values(), *rest]


def proximity_score(query, text):
    """Reward coverage and consecutive query terms without model weights."""
    wanted, passage = terms(query), terms(text)
    pairs = set(zip(wanted, wanted[1:]))
    coverage = len(set(wanted).intersection(passage)) / max(1, len(set(wanted)))
    adjacent = len(pairs.intersection(zip(passage, passage[1:]))) / max(1, len(pairs))
    return coverage + adjacent


class RAGService:
    def __init__(self, semantic=True):
        self.semantic = semantic and os.getenv("RAG_EMBEDDINGS", "1") != "0"
        self.embedder = None
        self.model = None
        self.lock = threading.Lock()
        self.reranking = os.getenv("RAG_RERANK", "1") != "0"
        self.neural = self.semantic
        self.reranker = None
        self.rank_lock = threading.Lock()

    def rerank(self, query, hits):
        if len(hits) < 2:
            return hits
        scores = None
        with self.rank_lock:
            if self.neural:
                try:
                    if self.reranker is None:
                        from sentence_transformers import CrossEncoder
                        self.reranker = CrossEncoder(RERANK_MODEL, max_length=512)
                    pairs = [(query, h["text"]) for h in hits]
                    values = np.asarray(self.reranker.predict(pairs, batch_size=8, show_progress_bar=False))
                    if values.shape != (len(hits),) or not np.isfinite(values).all():
                        raise ValueError("Invalid reranker scores")
                    scores = values
                except Exception as error:
                    logging.warning("Using passage proximity reranking (%s)", type(error).__name__)
                    self.neural = False
                    self.reranker = None
        if scores is None:
            scores = [h["score"] + proximity_score(query, h["text"]) for h in hits]
        for hit, score in zip(hits, scores):
            hit["rerank_score"] = float(score)
        return sorted(hits, key=lambda h: h["rerank_score"], reverse=True)

    def encode(self, texts):
        if not self.semantic:
            return None
        with self.lock:
            try:
                if self.embedder is None:
                    try:
                        from sentence_transformers import SentenceTransformer
                    except ImportError:
                        from fastembed import TextEmbedding
                        self.model = "BAAI/bge-small-en-v1.5"
                        self.embedder = TextEmbedding(model_name=self.model, threads=2)
                    else:
                        self.model = "sentence-transformers/all-MiniLM-L6-v2"
                        self.embedder = SentenceTransformer(self.model)
                if hasattr(self.embedder, "encode"):
                    vectors = self.embedder.encode(texts, show_progress_bar=False)
                else:
                    vectors = list(self.embedder.embed(texts, batch_size=16))
                vectors = np.asarray(vectors, dtype="<f4")
                return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)
            except Exception as error:
                logging.warning("Using keyword retrieval: embedding backend unavailable (%s)", type(error).__name__)
                self.semantic = False
                return None

    def filenames(self, db, chat_id):
        rows = db.query(Document.filename).filter_by(conversation_id=chat_id).order_by(Document.id)
        return [name for name, in rows]

    def overview(self, db, chat_id, top_k=8):
        """Sample across each file instead of ranking pages against the word 'summary'."""
        rows = (db.query(DocumentChunk, Document.filename).join(Document)
                .filter(Document.conversation_id == chat_id)
                .order_by(Document.id, DocumentChunk.position).all())
        groups = {}
        for chunk, name in rows:
            groups.setdefault(name, []).append(chunk)
        passages = []
        for index, (name, chunks) in enumerate(groups.items()):
            count = min(len(chunks), top_k // len(groups) + int(index < top_k % len(groups)))
            for section in np.array_split(np.arange(len(chunks)), count) if count else []:
                # Prefer substantive text over page headers and isolated page numbers.
                chunk = max((chunks[i] for i in section), key=lambda c: min(350, len(c.content)))
                passages.append(dict(source=name, page=chunk.page, chunk_id=chunk.position,
                                     text=chunk.content))
        return passages

    def add_document(self, db: Session, chat_id: int, filename: str, raw: bytes):
        if len(raw) > MAX_BYTES:
            raise ValueError("Each document must be 10 MB or smaller.")
        name = filename.replace("\\", "/").split("/")[-1][-255:]
        digest = hashlib.sha256(raw).hexdigest()
        existing = db.query(Document).filter_by(conversation_id=chat_id)
        if existing.filter_by(digest=digest).first():
            return 0
        if existing.filter_by(filename=name).first():
            raise ValueError("A different document already has this name. Rename the new file.")
        document = Document(conversation_id=chat_id, filename=name, digest=digest)
        for number, text in pages(name, raw):
            for chunk in chunk_text(text.replace("\x00", "")):
                if len(document.chunks) >= MAX_CHUNKS:
                    raise ValueError("Document too long. Split it into smaller files.")
                document.chunks.append(DocumentChunk(
                    page=number, position=len(document.chunks) + 1, content=chunk,
                ))
        if not document.chunks:
            raise ValueError("No readable text found. Scanned PDFs need OCR before upload.")
        vectors = self.encode([c.content for c in document.chunks])
        if vectors is not None:
            document.embedding_model = self.model
            for chunk, vector in zip(document.chunks, vectors):
                chunk.vector = vector.tobytes()
        db.add(document)
        db.flush()
        return len(document.chunks)

    def search(self, db: Session, chat_id: int, query: str, top_k=6, *, rerank=True):
        rows = (db.query(DocumentChunk, Document).join(Document)
                .filter(Document.conversation_id == chat_id)
                .order_by(Document.id, DocumentChunk.position).all())
        if not rows or top_k <= 0:
            return []
        words = set(terms(query))
        overview = bool(re.search(r"\b(summari[sz]e|summary|overview|compare|differences?|both|each)\b", query, re.I))
        counts = [Counter(terms(c.content)) for c, _ in rows]
        frequency = Counter(w for count in counts for w in count)
        avg = max(1, sum(sum(c.values()) for c in counts) / len(rows))
        query_vec = self.encode([query]) if any(c.vector for c, _ in rows) else None
        candidates = []
        for (chunk, doc), count in zip(rows, counts):
            # BM25 length normalization prevents long passages dominating short answers.
            norm = 1.2 * (0.25 + 0.75 * sum(count.values()) / avg)
            lexical = sum(
                math.log(1 + (len(rows) - frequency[w] + 0.5) / (frequency[w] + 0.5))
                * count[w] * 2.2 / (count[w] + norm) for w in words if w in count
            )
            similarity = 0.0
            if query_vec is not None and chunk.vector and doc.embedding_model == self.model:
                similarity = float(query_vec[0] @ np.frombuffer(chunk.vector, dtype="<f4"))
            named = doc.filename.casefold() in query.casefold()
            if not (overview or named or lexical or similarity >= 0.38):
                continue
            score = lexical / (1 + lexical) + max(0, similarity) + int(named)
            candidates.append(dict(source=doc.filename, page=chunk.page, chunk_id=chunk.position,
                                   text=chunk.content, score=round(score, 4)))
        candidates.sort(key=lambda item: -item["score"])
        if overview:
            candidates = diverse_order(candidates)
        if self.reranking and rerank:
            candidates = self.rerank(query, candidates[:max(20, top_k)])
            candidates.sort(key=lambda h: h["source"].casefold() not in query.casefold())
            if overview:
                candidates = diverse_order(candidates)
        return candidates[:top_k]


rag_service = RAGService()
