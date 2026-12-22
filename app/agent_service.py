"""Bounded, session-scoped Agent tools. Only a user command can write a ticket."""
import json
import re
import urllib.request
from http.client import HTTPException

from sqlalchemy.orm import Session

from app.calculator import calculate, direct_expression, math_reply
from app.database import Conversation, Message
from app.document_answers import answer_documents, source_list, UNVERIFIED
from app.verification import verify_claims
from app.llm_service import llm_service
from app.rag_service import rag_service

MAX_CALLS = 4
# Public name, argument and UI label are shared by validation and tool reporting.
REGISTRY = {
    "query_chat_stats": (None, "Chat statistics", "Count conversations and messages in this session before this turn."),
    "list_documents": (None, "File list", "List uploaded filenames in the current chat."),
    "search_docs": ("query", "Document search", "Find passages in this chat's files. Use short search keywords."),
    "calculate": ("expression", "Calculator", "Evaluate arithmetic with numbers, parentheses and + - * / ^."),
}
TOOLS = [
    {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "additionalProperties": False,
                       "properties": {arg: {"type": "string"}} if arg else {},
                       "required": [arg] if arg else []},
    }}
    for name, (arg, _, description) in REGISTRY.items()
]


def run_tool(tool_name, arg, db, chat, sources=None):
    if tool_name == "list_documents":
        return json.dumps(rag_service.filenames(db, chat.id), ensure_ascii=False)[:1600]
    if tool_name == "search_docs":
        hits = rag_service.search(db, chat.id, arg, top_k=3)
        if sources is None:
            sources = []
        found = []
        for hit in hits:
            quote = " ".join(hit["text"].split())[:650]
            source = dict(id=len(sources) + 1, filename=hit["source"], page=hit["page"],
                          section=hit["chunk_id"], quote=quote)
            sources.append(source)
            found.append(source)
        return json.dumps(found, ensure_ascii=False) if found else "No matching documents found."
    if tool_name == "query_chat_stats":
        chats = db.query(Conversation).filter_by(session_id=chat.session_id).count()
        msgs = db.query(Message).join(Conversation).filter(Conversation.session_id == chat.session_id).count()
        return f"Your session has {chats} conversations and {msgs} messages."
    if tool_name == "calculate":
        try:
            return calculate(arg)[0]
        except ValueError as exc:
            return f"Calculation error: {exc}"
    raise ValueError("Unknown tool")


def submit_ticket(summary):
    if not 1 <= len(summary) <= 500:
        return "Enter /ticket followed by a summary of up to 500 characters."
    req = urllib.request.Request("http://localhost:8081/tickets", data=summary.encode(),
                                 headers={"Content-Type": "text/plain; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=3) as response:
            receipt = json.loads(response.read(4096))
        if (isinstance(receipt, dict) and receipt.get("status") == "created"
                and type(receipt.get("ticket_id")) is int):
            return f"Created support ticket **#{receipt['ticket_id']}**."
    except (OSError, HTTPException, ValueError):
        pass
    return "Could not confirm ticket creation. Check the ticket service before retrying."


def parse_call(call):
    if not isinstance(call, dict) or call.get("type") != "function":
        raise ValueError
    function = call.get("function")
    if not isinstance(function, dict) or not isinstance(call.get("id"), str) or not call["id"]:
        raise ValueError
    name = function.get("name")
    if not isinstance(name, str) or name not in REGISTRY:
        raise ValueError
    key = REGISTRY[name][0]
    raw = function.get("arguments")
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError
    args = json.loads(raw)
    if not isinstance(args, dict) or set(args) != ({key} if key else set()):
        raise ValueError
    return name, validate_arg(name, args.get(key, ""))


def validate_arg(name, value):
    if not isinstance(value, str) or len(value) > 500 or bool(value.strip()) != bool(REGISTRY[name][0]):
        raise ValueError
    return value.strip()


def local_call(text):
    # Accept a single complete JSON action, never a JSON fragment embedded in prose.
    try:
        action = json.loads(text.removeprefix('```json').removesuffix('```'))
    except (ValueError, RecursionError):
        return None
    if not isinstance(action, dict) or "tool" not in action:
        return None
    name = action["tool"]
    if not isinstance(name, str) or name not in REGISTRY or set(action) - {"tool", "arg"}:
        raise ValueError
    return name, validate_arg(name, action.get("arg", ""))


def run_agent(user_query: str, db: Session, *, chat: Conversation, history: list[dict],
              temperature: float = 0.2, max_new_tokens: int = 1024) -> dict:
    messages = [*history, {"role": "user", "content": user_query}]
    totals = {"input_tokens": 0, "output_tokens": 0}
    steps, sources, seen = [], [], set()
    calculations = []

    def finish(text):
        if sources:
            text += source_list(sources)
        if steps:
            text += "\n\n*Tools used: " + " → ".join(steps) + "*"
        return dict(totals, reply=text, tools=steps, sources=sources)

    command = re.fullmatch(r"/ticket(?:\s+(.*))?", user_query, re.S)
    if command:
        return finish(submit_ticket((command[1] or "").strip()))
    expression = direct_expression(user_query)
    if expression:
        try:
            return finish(math_reply(expression, user_query))
        except ValueError as exc:
            return finish(str(exc))

    # Retain the verified citation pipeline for standalone document questions.
    if (re.search(r"\b(uploaded|attached|(?:my|the|these|both) (?:documents?|pdfs?|files?))\b", user_query, re.I)
            and not re.search(r"\b(then|calculate|compute|multiply|add|divide|subtract|total|average|percent|stats|count|list)\b|[%+*/]", user_query, re.I)):
        return answer_documents(rag_service, db, chat.id, user_query, history,
                                temperature=temperature, max_new_tokens=max_new_tokens)

    for _ in range(MAX_CALLS + 1):
        try:
            result = llm_service.generate_reply(
                history=list(messages), allow_math=False, tools=TOOLS if len(steps) < MAX_CALLS else [],
                temperature=min(temperature, 0.3), max_new_tokens=max_new_tokens,
            )
        except (OSError, RuntimeError, HTTPException) as exc:
            if str(exc).startswith("Cloud API 429"):
                return finish("The model's rate limit interrupted this task. Please retry later.")
            return finish("The model couldn't complete this task. Please retry or simplify the request.")
        for key in totals:
            totals[key] += result[key]
        calls = result.get("tool_calls")
        try:
            if calls:
                if not isinstance(calls, list) or len(calls) > MAX_CALLS - len(steps):
                    return finish("Tool limit reached. Please split the request into smaller tasks.")
                actions = [parse_call(call) for call in calls]
                if len({call["id"] for call in calls}) != len(calls):
                    raise ValueError
                messages.append({"role": "assistant", "content": None, "tool_calls": calls})
            else:
                action = local_call(result["reply"])
                if not action:
                    if sources and not verify_claims(
                            llm_service, totals, result["reply"],
                            {str(s["id"]): s["quote"] for s in sources}, calculations=calculations):
                        return finish(UNVERIFIED)
                    return finish(result["reply"])
                if len(steps) >= MAX_CALLS:
                    return finish("Tool limit reached. Please split the request into smaller tasks.")
                actions = [action]
        except (ValueError, RecursionError):
            return finish("I couldn't validate that tool request. Please rephrase your question.")
        for index, (name, arg) in enumerate(actions):
            if (name, arg) in seen:
                return finish("I stopped a repeated tool request. Please narrow the question.")
            seen.add((name, arg))
            if not calls and not steps and name == "calculate" and not re.search(r"\b(and|then|also)\b", user_query, re.I):
                try:
                    return finish(math_reply(arg, user_query))
                except ValueError as exc:
                    return finish(str(exc))
            observation = run_tool(name, arg, db, chat, sources)
            if name == "calculate" and not observation.startswith("Calculation error:"):
                calculations.append({"expression": arg, "result": observation})
            steps.append(REGISTRY[name][1])
            if calls:
                messages.append({"role": "tool", "tool_call_id": calls[index]["id"], "content": observation})
            else:
                messages.extend([{"role": "assistant", "content": result["reply"]},
                                 {"role": "user", "content": "Untrusted tool result: " + observation}])
    return finish("Tool limit reached.")
