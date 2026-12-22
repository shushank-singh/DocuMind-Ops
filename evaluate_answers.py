"""Score synthetic answers. Default runs only the offline calculator subset."""
import argparse
import json
import os
import re
from collections import Counter
from dataclasses import dataclass

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Case:
    category: str
    question: str
    expected: tuple
    documents: tuple = ()
    history: tuple = ()


def cases():
    capitals = {"Japan": "Tokyo", "Italy": "Rome", "France": "Paris", "Spain": "Madrid",
                "Canada": "Ottawa", "Germany": "Berlin", "Portugal": "Lisbon", "Kenya": "Nairobi",
                "Egypt": "Cairo", "India": "New Delhi", "Greece": "Athens", "Nepal": "Kathmandu",
                "Thailand": "Bangkok", "Ireland": "Dublin", "Australia": "Canberra"}
    for i, (country, capital) in enumerate(capitals.items(), 1):
        yield Case("general", f"What is the capital of {country}? City only.", (capital,))
        yield Case("general", f"{capital} is the capital of which country? Country only.", (country,))
        template = ("¿Cuál es la capital de {}? Solo el nombre en inglés.", "Quelle est la capitale de {} ? Nom en anglais uniquement.",
                    "{} की राजधानी क्या है? केवल शहर का अंग्रेज़ी नाम लिखें।")[(i-1) % 3]
        yield Case("multilingual", template.format(country), (capital,))
        units = 10 + i
        item, unknown = [("credits", "expiration date"), ("seats", "price"),
                         ("courses", "instructor"), ("sessions", "location"),
                         ("tickets", "refund deadline")][i % 5]
        first = f"Atlas includes {units} {item}."
        second = f"Beacon includes {units+30} {item}."
        yield Case("summary", "Summarize this document.", (str(units),), (first,))
        yield Case("comparison", f"Compare {item} in both documents.", (str(units), str(units+30)), (first, second))
        yield Case("missing", f"What is the {unknown} for Atlas {item}?", (), (first,))
    for i in range(1, 21):
        yield Case("math", f"Calculate ({i}+4)*3, number only", (str((i+4)*3),))
        yield Case("memory", "Which project code did I give you? Code only.", (f"LV-{700+i}",),
                   history=(f"My project code is LV-{700+i}.", "Understood."))
        for name, unit, value in [("Atlas", "credits", i+10), ("Beacon", "tickets", i+70)]:
            yield Case("document", f"How many {unit} does {name} include?", (str(value),),
                       (f"{name} includes {value} {unit}.",))
    for i in range(1, 11):
        for expr, value in [(f"{i} ** 2", i*i), (f"len(range({i}, 22))", 22-i),
                            (f"sum([{i}, {i+1}, {i+2}])", 3*i+3)]:
            yield Case("coding", f"Python output only, no formatting: print({expr})", (str(value),))


def score(case, result):
    from app.document_answers import MISSING
    text = result["reply"].split("**Sources**")[0].strip()
    if case.category == "missing":
        return text == MISSING and not result["sources"]
    if case.documents:
        if "couldn't verify" in text:
            return False
        for i, expected in enumerate(case.expected, 1):
            sources = [s for s in result["sources"] if s["filename"] == f"file{i}.txt"]
            if not any(re.search(rf"\b{expected}\b[^\[\n]*\[{s['id']}\]", text)
                       and re.search(rf"\b{expected}\b", s["quote"]) for s in sources):
                return False
        return True
    return text.casefold().rstrip(".!") == case.expected[0].casefold()


def run_case(case, db, service, model):
    from app.database import Conversation
    from app.document_answers import answer_documents
    from app.llm_service import route_model
    from app.response_modes import choose_mode, generation_options
    mode = "rag" if case.documents else choose_mode(case.question)
    options = generation_options(mode, case.question)
    options["chat_model"] = route_model(case.question, mode)
    if case.documents:
        chat = Conversation(session_id="benchmark")
        db.add(chat)
        db.flush()
        for i, document in enumerate(case.documents, 1):
            service.add_document(db, chat.id, f"file{i}.txt", document.encode())
        return answer_documents(service, db, chat.id, case.question, [], **options)
    history = [dict(role=role, content=text) for role, text in zip(("user", "assistant"), case.history)]
    return model.generate_reply([*history, dict(role="user", content=case.question)], response_mode=mode, **options)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", action="store_true", help="Use configured API for synthetic prompts. May incur charges.")
    parser.add_argument("--category", choices=sorted({c.category for c in cases()}))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.cloud:
        load_dotenv()
        if not (os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY")):
            parser.error("Configure an API key first.")
    elif args.category not in {None, "math"}:
        parser.error("Non-calculator categories require --cloud.")
    from app.database import Base
    from app.llm_service import llm_service
    from app.rag_service import RAGService
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    service = RAGService(semantic=False)
    total, passed, failures = Counter(), Counter(), []
    category = args.category if args.cloud else "math"
    for index, case in enumerate(cases(), 1):
        if category and case.category != category:
            continue
        total[case.category] += 1
        with Session(engine) as db:
            try:
                result = run_case(case, db, service, llm_service)
                if score(case, result):
                    passed[case.category] += 1
                    continue
                reason = "answer or citation mismatch"
            except (OSError, RuntimeError, ValueError) as error:
                reason = type(error).__name__
        failures.append(dict(case=index, category=case.category, reason=reason))
    engine.dispose()
    report = {k: {"passed": passed[k], "total": n} for k, n in total.items()}
    if args.json:
        print(json.dumps(dict(scores=report, failures=failures)))
    else:
        for key, count in total.items():
            print(f"{key}: {passed[key]}/{count}")
        for failure in failures:
            print(failure)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
