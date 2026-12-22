from collections import Counter
from unittest.mock import Mock

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.document_answers import MISSING
from app.rag_service import RAGService
from evaluate_answers import cases, run_case, score


def test_benchmark_rubrics():
    suite = list(cases())
    assert len(set(suite)) == 200
    assert Counter(c.category for c in suite) == {
        "general": 30, "coding": 30, "math": 20, "document": 40, "summary": 15,
        "comparison": 15, "memory": 20, "multilingual": 15, "missing": 15,
    }
    for case in suite:
        assert not score(case, {"reply": "unrelated", "sources": []})
        if case.category == "missing":
            assert score(case, {"reply": MISSING, "sources": []})
        elif case.documents:
            sources = [dict(id=i, filename=f"file{i}.txt", quote=d) for i, d in enumerate(case.documents, 1)]
            answer = " ".join(f"{v} [{i}]." for i, v in enumerate(case.expected, 1))
            assert score(case, dict(reply=answer, sources=sources))
            if case.category == "comparison":
                assert not score(case, dict(reply=f"{case.expected[0]} [2]. {case.expected[1]} [1].", sources=sources))
        else:
            assert score(case, {"reply": case.expected[0]})


def test_document_benchmark_runs_with_temporary_database(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    case = next(c for c in cases() if c.category == "document")
    model = Mock()
    model.generate_reply.return_value = {
        "reply": '{"answer":"Atlas includes 11 credits [1].","evidence":[{"id":1,"quote":"Atlas includes 11 credits."}]}'}
    monkeypatch.setattr("app.document_answers.llm_service", model)
    with Session(engine) as db:
        assert score(case, run_case(case, db, RAGService(semantic=False), model))
        model.generate_reply.assert_called_once()
    engine.dispose()
