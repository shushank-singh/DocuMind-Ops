"""Simple RAG & LLM evaluation script for retrieval hit-rate and answer faithfulness."""

from app.llm_service import llm_service
from app.rag_service import rag_service

TEST_CASES = [
    {
        "doc": "DocuMind Ops uses FAISS for vector search and SQLite for chat logs.",
        "question": "What vector database does DocuMind Ops use?",
        "expected_keyword": "faiss",
    },
    {
        "doc": "Rate limiting in DocuMind Ops allows 20 requests per minute per IP.",
        "question": "What is the rate limit per minute?",
        "expected_keyword": "20",
    },
]


def run_eval() -> None:
    retrieval_hits = 0
    faithful_answers = 0

    for idx, case in enumerate(TEST_CASES, start=1):
        rag_service.add_document(f"eval_{idx}.txt", case["doc"].encode("utf-8"))
        hits = rag_service.search(case["question"], top_k=1)
        retrieved_text = hits[0]["text"].lower() if hits else ""
        if case["expected_keyword"] in retrieved_text:
            retrieval_hits += 1

        prompt = f"Context: {retrieved_text}\nQuestion: {case['question']}"
        res = llm_service.generate_reply([{"role": "user", "content": prompt}], temperature=0.1, max_new_tokens=60)
        if case["expected_keyword"] in res["reply"].lower():
            faithful_answers += 1

        print(f"Case {idx} | Retrieved: {bool(hits)} | Answer: {res['reply']}")

    total = len(TEST_CASES)
    print(f"\nRetrieval Hit Rate: {retrieval_hits}/{total}")
    print(f"Faithful Answers:   {faithful_answers}/{total}")


if __name__ == "__main__":
    run_eval()
