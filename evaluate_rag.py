"""Evaluate retrieval in a temporary database. Add --answers to test generation too."""
import argparse

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base, Conversation
from app.document_answers import answer_documents
from app.rag_service import RAGService


CASES = [
    ("ops.txt", "DocuMind uses NumPy for vector search.", "Which library handles vector search?", "numpy"),
    ("limits.txt", "Rate limiting allows 20 requests per minute per IP.", "What is the rate limit per minute?", "20"),
    ("garage.txt", "Automobile repair is available on Tuesday.", "When can I get my car fixed?", "tuesday"),
    ("returns.txt", "Customers have thirty days to return a purchase.", "How long is the return window?", "thirty"),
]


def run_eval():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", action="store_true")
    args = parser.parse_args()
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    service = RAGService()
    with Session(engine) as db:
        chat = Conversation(session_id="eval")
        db.add(chat)
        db.flush()
        for name, text, _, _ in CASES:
            service.add_document(db, chat.id, name, text.encode())
        service.add_document(db, chat.id, "windows.txt",
                             b"Return window handles to the window repair desk. Return window frames separately.")
        print("Embedding backend:", service.model if service.semantic else "keyword only")
        original = retrieved = answered = 0
        for name, _, question, expected in CASES:
            before = service.search(db, chat.id, question, top_k=1, rerank=False)
            old = before[0]["source"] if before else None
            original += int(old == name)
            hits = service.search(db, chat.id, question, top_k=1)
            found = hits[0]["source"] if hits else None
            print(question, "baseline:", old, "configured:", found)
            retrieved += int(found == name)
            if args.answers:
                result = answer_documents(service, db, chat.id, question, [], temperature=0.1, max_new_tokens=600)
                print(result["reply"])
                answered += int(expected in result["reply"].split("**Sources**")[0].lower()
                                and any(s["filename"] == name for s in result["sources"]))
        print(f"Baseline: {original}/{len(CASES)}. Configured: {retrieved}/{len(CASES)}")
        if args.answers:
            print(f"Expected keyword and source: {answered}/{len(CASES)}")
    engine.dispose()


if __name__ == "__main__":
    run_eval()
