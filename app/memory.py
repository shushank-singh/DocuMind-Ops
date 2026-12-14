"""Build a bounded model context without changing the stored transcript."""

import re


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
