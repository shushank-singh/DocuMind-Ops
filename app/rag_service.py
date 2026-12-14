import io
import re
from pypdf import PdfReader

try:
    import faiss
    import numpy as np
    from sentence_transformers import SentenceTransformer

    HAS_VECTOR_RAG = True
except ImportError:
    HAS_VECTOR_RAG = False

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


def extract_text(filename: str, raw_bytes: bytes) -> str:
    """Extract plain text from .pdf, .txt, or .md files."""
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)
    return raw_bytes.decode("utf-8", errors="ignore")


def chunk_text(text: str, chunk_size: int = 400, overlap: int = 80) -> list[str]:
    """Split text into overlapping character chunks."""
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks = []
    start = 0
    while start < len(clean):
        end = start + chunk_size
        chunks.append(clean[start:end])
        start += chunk_size - overlap
    return chunks


class RAGService:
    """Manages per-chat document chunking, FAISS vector search, and keyword fallback."""

    def __init__(self, model_name: str = EMBEDDING_MODEL_NAME):
        self.model_name = model_name
        self.embedder = None
        self.dim: int = 384
        self.indexes: dict[int, object] = {}
        self.chunks_by_chat: dict[int, list[dict]] = {}

    def load(self) -> None:
        """Lazy-load the embedding model if vector RAG is installed."""
        if not HAS_VECTOR_RAG or self.embedder is not None:
            return
        self.embedder = SentenceTransformer(self.model_name)
        self.dim = self.embedder.get_sentence_embedding_dimension()

    def _get_index(self, chat_id: int):
        if chat_id not in self.indexes:
            self.indexes[chat_id] = faiss.IndexFlatIP(self.dim) if HAS_VECTOR_RAG else None
            self.chunks_by_chat[chat_id] = []
        return self.indexes[chat_id]

    def clear_chat(self, chat_id: int) -> None:
        self.indexes.pop(chat_id, None)
        self.chunks_by_chat.pop(chat_id, None)

    def chunk_count(self, chat_id: int | None = None) -> int:
        if chat_id is None:
            return sum(len(c) for c in self.chunks_by_chat.values())
        return len(self.chunks_by_chat.get(chat_id, []))

    def add_document(self, filename: str, raw_bytes: bytes, chat_id: int = 0) -> int:
        """Parse, chunk, and index a document into a specific chat."""
        self.load()
        text = extract_text(filename, raw_bytes)
        text_chunks = chunk_text(text)
        if not text_chunks:
            return 0

        index = self._get_index(chat_id)
        if HAS_VECTOR_RAG and index is not None:
            embeddings = self.embedder.encode(text_chunks, normalize_embeddings=True)
            index.add(np.array(embeddings, dtype="float32"))

        for idx, chunk in enumerate(text_chunks):
            self.chunks_by_chat[chat_id].append(
                {"source": filename, "chunk_id": idx, "text": chunk}
            )
        return len(text_chunks)

    def search(self, query: str, chat_id: int = 0, top_k: int = 3) -> list[dict]:
        """Return the top-k most relevant chunks (FAISS vector search or keyword fallback)."""
        chat_chunks = self.chunks_by_chat.get(chat_id, [])
        if not chat_chunks:
            return []

        index = self.indexes.get(chat_id)
        if HAS_VECTOR_RAG and index is not None and index.ntotal > 0:
            self.load()
            q_emb = self.embedder.encode([query], normalize_embeddings=True)
            scores, indices = index.search(
                np.array(q_emb, dtype="float32"), min(top_k, index.ntotal)
            )
            results = []
            for score, idx in zip(scores[0], indices[0]):
                if idx != -1:
                    item = chat_chunks[idx].copy()
                    item["score"] = round(float(score), 3)
                    results.append(item)
            return results

        # Lightweight keyword overlap fallback for cloud tiers without torch/faiss
        q_words = set(re.findall(r"\w+", query.lower()))
        scored = []
        for chunk in chat_chunks:
            c_words = set(re.findall(r"\w+", chunk["text"].lower()))
            overlap = len(q_words & c_words)
            score = round(overlap / max(len(q_words), 1), 3)
            item = chunk.copy()
            item["score"] = score
            scored.append(item)
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]


rag_service = RAGService()
