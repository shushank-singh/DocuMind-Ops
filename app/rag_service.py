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
    """Manages document chunking, embeddings, and FAISS vector search."""

    def __init__(self, model_name: str = EMBEDDING_MODEL_NAME):
        self.model_name = model_name
        self.embedder: SentenceTransformer | None = None
        self.index: faiss.IndexFlatIP | None = None
        self.chunks: list[dict] = []

    def load(self) -> None:
        """Lazy-load the embedding model and initialize the FAISS index."""
        if self.embedder is not None:
            return
        self.embedder = SentenceTransformer(self.model_name)
        dim = self.embedder.get_sentence_embedding_dimension()
        self.index = faiss.IndexFlatIP(dim)

    def add_document(self, filename: str, raw_bytes: bytes) -> int:
        """Parse, chunk, embed, and index a document into FAISS."""
        self.load()
        text = extract_text(filename, raw_bytes)
        text_chunks = chunk_text(text)
        if not text_chunks:
            return 0

        embeddings = self.embedder.encode(text_chunks, normalize_embeddings=True)
        self.index.add(np.array(embeddings, dtype="float32"))

        for idx, chunk in enumerate(text_chunks):
            self.chunks.append({"source": filename, "chunk_id": idx, "text": chunk})
        return len(text_chunks)

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """Return the top-k most semantically similar chunks for a query."""
        if self.index is None or self.index.ntotal == 0:
            return []
        self.load()
        q_emb = self.embedder.encode([query], normalize_embeddings=True)
        scores, indices = self.index.search(np.array(q_emb, dtype="float32"), min(top_k, self.index.ntotal))

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx != -1:
                item = self.chunks[idx].copy()
                item["score"] = round(float(score), 3)
                results.append(item)
        return results


rag_service = RAGService()
