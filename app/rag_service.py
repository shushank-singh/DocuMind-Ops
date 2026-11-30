import io
import faiss
import numpy as np
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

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
    """Manages per-chat document chunking, embeddings, and FAISS vector search."""

    def __init__(self, model_name: str = EMBEDDING_MODEL_NAME):
        self.model_name = model_name
        self.embedder: SentenceTransformer | None = None
        self.dim: int = 384
        self.indexes: dict[int, faiss.IndexFlatIP] = {}
        self.chunks_by_chat: dict[int, list[dict]] = {}

    def load(self) -> None:
        """Lazy-load the embedding model."""
        if self.embedder is not None:
            return
        self.embedder = SentenceTransformer(self.model_name)
        self.dim = self.embedder.get_sentence_embedding_dimension()

    def _get_index(self, chat_id: int) -> faiss.IndexFlatIP:
        if chat_id not in self.indexes:
            self.indexes[chat_id] = faiss.IndexFlatIP(self.dim)
            self.chunks_by_chat[chat_id] = []
        return self.indexes[chat_id]

    def chunk_count(self, chat_id: int | None = None) -> int:
        if chat_id is None:
            return sum(len(c) for c in self.chunks_by_chat.values())
        return len(self.chunks_by_chat.get(chat_id, []))

    def add_document(self, filename: str, raw_bytes: bytes, chat_id: int = 0) -> int:
        """Parse, chunk, embed, and index a document into a specific chat's FAISS index."""
        self.load()
        text = extract_text(filename, raw_bytes)
        text_chunks = chunk_text(text)
        if not text_chunks:
            return 0

        index = self._get_index(chat_id)
        embeddings = self.embedder.encode(text_chunks, normalize_embeddings=True)
        index.add(np.array(embeddings, dtype="float32"))

        for idx, chunk in enumerate(text_chunks):
            self.chunks_by_chat[chat_id].append(
                {"source": filename, "chunk_id": idx, "text": chunk}
            )
        return len(text_chunks)

    def search(self, query: str, chat_id: int = 0, top_k: int = 3) -> list[dict]:
        """Return the top-k most semantically similar chunks for a chat."""
        index = self.indexes.get(chat_id)
        if index is None or index.ntotal == 0:
            return []
        self.load()
        q_emb = self.embedder.encode([query], normalize_embeddings=True)
        scores, indices = index.search(
            np.array(q_emb, dtype="float32"), min(top_k, index.ntotal)
        )

        chat_chunks = self.chunks_by_chat[chat_id]
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx != -1:
                item = chat_chunks[idx].copy()
                item["score"] = round(float(score), 3)
                results.append(item)
        return results


rag_service = RAGService()
