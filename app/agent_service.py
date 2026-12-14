import json
import re
import urllib.parse
import urllib.request
from sqlalchemy.orm import Session
from app.calculator import calculate, direct_expression, is_word_problem, math_reply

from app.database import Conversation, Message
from app.document_answers import answer_documents
from app.llm_service import llm_service
from app.rag_service import rag_service

AGENT_SYSTEM_PROMPT = """You are an AI Agent with access to these tools:
1. search_docs(query) - Search uploaded documents.
2. query_chat_stats(unused) - Get conversation and message counts for this session.
3. calculate(expression) - Evaluate a math expression like 25 * 4.
4. create_ticket(summary) - Create a support ticket in the Java microservice.
5. generate_image(prompt) - Generate an image URL for a visual prompt.

If you need a tool, reply ONLY with valid JSON: {"tool": "<name>", "arg": "<input>"}
Otherwise, reply directly to the user."""


def run_tool(tool_name: str, arg: str, db: Session, chat: Conversation) -> str:
    """Execute a registered agent tool and return its string observation."""
    if tool_name == "search_docs":
        hits = rag_service.search(db, chat.id, arg, top_k=3)
        if not hits:
            return "No matching documents found."
        return "\n".join(f"[{h['source']}] {h['text']}" for h in hits)

    if tool_name == "query_chat_stats":
        chats = db.query(Conversation).filter_by(session_id=chat.session_id).count()
        msgs = db.query(Message).join(Conversation).filter(Conversation.session_id == chat.session_id).count()
        return f"Your session has {chats} conversations and {msgs} messages."

    if tool_name == "calculate":
        try:
            return calculate(arg)[0]
        except ValueError as exc:
            return f"Calculation error: {exc}"

    if tool_name == "create_ticket":
        try:
            req = urllib.request.Request(
                "http://localhost:8081/tickets",
                data=arg.encode("utf-8"),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.read().decode("utf-8")
        except Exception as exc:
            return f"Java TicketServer unavailable: {exc}"

    if tool_name == "generate_image":
        encoded = urllib.parse.quote(arg.strip() or "abstract art")
        return f"![{arg}](https://image.pollinations.ai/prompt/{encoded}?nologo=true)"

    return f"Unknown tool: {tool_name}"


def run_agent(user_query: str, db: Session, *, chat: Conversation, history: list[dict],
              temperature: float = 0.2, max_new_tokens: int = 150) -> dict:
    """Run a 2-step Think -> Tool -> Observe -> Answer workflow."""
    if re.search(r"\b(uploaded|attached|(?:my|the|these|both) (?:documents?|pdfs?|files?))\b", user_query, re.I):
        return answer_documents(rag_service, db, chat.id, user_query, history,
                                temperature=temperature, max_new_tokens=max_new_tokens)
    if direct_expression(user_query) or is_word_problem(user_query):
        return llm_service.generate_reply(
            [*history, {"role": "user", "content": user_query}],
            temperature=temperature, max_new_tokens=max_new_tokens,
        )
    plan = llm_service.generate_reply(
        allow_math=False,
        history=[*history, {"role": "user", "content": f"{AGENT_SYSTEM_PROMPT}\n\nUser: {user_query}"}],
        temperature=temperature,
        max_new_tokens=max_new_tokens,
    )

    raw_reply = plan["reply"]
    tool_used = None

    match = re.search(r"\{.*?\}", raw_reply, re.DOTALL)
    if match:
        try:
            action = json.loads(match.group(0))
            tool_name = action.get("tool")
            arg = str(action.get("arg", ""))
            if tool_name in {"search_docs", "query_chat_stats", "calculate", "create_ticket", "generate_image"}:
                if tool_name == "search_docs":
                    result = answer_documents(rag_service, db, chat.id, user_query, history,
                                              temperature=temperature, max_new_tokens=max_new_tokens)
                    for key in ("input_tokens", "output_tokens"):
                        result[key] += plan[key]
                    return result
                if tool_name == "calculate":
                    try:
                        plan["reply"] = math_reply(arg, user_query)
                    except ValueError as error:
                        plan["reply"] = str(error)
                    return plan
                observation = run_tool(tool_name, arg, db, chat)
                if tool_name == "generate_image":
                    return {
                        "reply": f"Here is your generated image:\n\n{observation}",
                        "input_tokens": plan["input_tokens"],
                        "output_tokens": plan["output_tokens"],
                    }
                final = llm_service.generate_reply(
                    allow_math=False,
                    history=[
                        *history,
                        {
                            "role": "user",
                            "content": f"Question: {user_query}\nFact: {observation}\nAnswer in plain, natural sentences without JSON.",
                        }
                    ],
                    temperature=temperature,
                    max_new_tokens=max_new_tokens,
                )
                return {
                    "reply": final["reply"],
                    "input_tokens": plan["input_tokens"] + final["input_tokens"],
                    "output_tokens": plan["output_tokens"] + final["output_tokens"],
                }
        except json.JSONDecodeError:
            pass

    if match:
        return llm_service.generate_reply(
            history=[*history, {"role": "user", "content": user_query}],
            temperature=temperature,
            max_new_tokens=max_new_tokens,
        )

    return plan
