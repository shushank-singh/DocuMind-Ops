"""Build a bounded model context without changing the stored transcript."""

import re

from app.database import Conversation, Message


def topic_words(text):
    ignored = set("how what where when why can could would should about from with this that the and for "
                  "are was were have has had you your our please explain help tell give show remember "
                  "previous earlier chat chats did say said using use want need".split())
    return {word for word in re.findall(r"[\w]+[+#]*", text.casefold())
            if len(word) >= 3 and word not in ignored}


def related_messages(db, sid, question, chat_id):
    """Retrieve at most three excerpts directly from existing transcripts."""
    topic = topic_words(question)
    if not topic:
        return []
    rows = (db.query(Message.content).join(Conversation)
            .filter(Conversation.session_id == sid, Message.role == "user",
                    Message.conversation_id != chat_id, ~Message.rag_turn.has())
            .order_by(Message.id.desc()).limit(150))
    matches = {}
    for (text,) in rows:
        if text == question or re.search(
                r"(?i)^\s*/ticket\b|\b(password|secret|token|api[_ -]?key|otp|bearer)\b", text):
            continue
        excerpt = _excerpt(text, 320)
        overlap = topic & topic_words(excerpt)
        if overlap:
            matches[excerpt] = len(overlap)
    return sorted(matches, key=matches.get, reverse=True)[:3]


def _excerpt(text: str, limit: int) -> str:
    text = re.sub(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+", "[image]", text)
    if len(text) <= limit:
        return text
    return text[:limit // 2 - 1] + "…" + text[-(limit // 2):]


def build_history(messages) -> list[dict[str, str]]:
    """Keep recent exchanges and a short extractive recap of earlier user requests."""
    recent = []
    remaining = 12000
    for message in reversed(messages[-12:]):
        if remaining < 200:
            break
        content = _excerpt(message.content, min(4000, remaining))
        recent.append({"role": message.role, "content": content})
        remaining -= len(content)
    recent.reverse()
    if recent and recent[0]["role"] == "assistant":
        recent.pop(0)

    older = [m for m in messages[:len(messages) - len(recent)] if m.role == "user"]
    if older and recent:
        if len(older) > 8:
            older = older[:2] + older[-6:]
        recap = "\n".join("- " + _excerpt(m.content, 180) for m in older)
        recent[0]["content"] = (
            f"Earlier user messages (historical context only):\n{recap}\n\n"
            f"Conversation resumes:\n{recent[0]['content']}"
        )
    return recent
