"""Route chat requests without giving a classifier permission to perform actions."""
import re
from datetime import datetime, timedelta, timezone

from app.image_service import is_image_request
from app.response_modes import asks_about_documents, choose_mode

FORMATS = {
    "py": r"\.py\b|python (?:script )?file\b",
    "csv": r"\bcsv\b",
    "xlsx": r"\b(?:xlsx|excel|spreadsheet|expense tracker)\b",
    "pptx": r"\b(?:pptx?|powerpoint|slides?|presentation|slide deck)\b",
    "docx": r"\b(?:docx|word doc(?:ument)?|word file|resume|résumé)\b",
    "pdf": r"\bpdf\b",
}


def file_type(text):
    if not re.search(r"\b(?:create|generate|save|export|download|turn|make|convert|give me|prepare|build|put)\b", text, re.I):
        return None
    if re.search(r"\b(?:how (?:to|can|do)|write (?:a )?(?:script|code)|(?:script|code|function) (?:that |to )?(?:creates?|generates?|exports?|saves?)|teach me|explain how)\b", text, re.I):
        return None
    target = re.split(r"\s+(?:as|into)\s+", text.lower())[-1]
    if re.search(r"\b(?:from|using|of) (?:this |my |the )?(?:uploaded )?pdf\b", target):
        target = re.split(r"\b(?:from|using|of)\b", target)[0]
    if re.search(r"\b(?:save|export|download)\b", text, re.I) and re.search(r"\bpython code$", target.rstrip(".!?")):
        return "py"
    for ext, pattern in FORMATS.items():
        if re.search(pattern, target):
            return ext
    return None


def clock_request(text):
    q = " ".join(text.casefold().replace("’", "'").split()).strip(" .?!")
    q = re.sub(r"^(?:please |can you |could you )?(?:tell me |give me |show me )?", "", q)
    q = re.sub(r"^(?:what(?:'s| is) |what |which |is it )?(?:the )?", "", q)
    q = re.sub(r"^(?:today(?:'s|s)? |current |local )", "", q)
    return re.fullmatch(r"(?:date|time|day)(?: (?:and|&) (?:date|time|day))?"
                        r"(?: is (?:it|today))?(?: today| right now| now)?(?: please)?", q)


def clock_reply(text, offset):
    zone = timezone(timedelta(minutes=offset)) if offset is not None else None
    now = datetime.now(zone) if zone else datetime.now().astimezone()
    value = now.strftime("%A, %d %B %Y")
    if "time" in text.casefold():
        value += now.strftime(" · %H:%M:%S (UTC%z)")
    return dict(reply=value, input_tokens=0, output_tokens=0, model_label="Clock")


def task_for(text, previous=None, has_files=False, attached=False):
    """Return an action for the current turn only."""
    q = text.strip().lower()
    matches = lambda pattern: re.search(pattern, q)
    kind = file_type(q)
    if kind:
        return "export", kind
    docs = attached or asks_about_documents(q) or matches(r"\b(?:uploaded|attached|both pdfs|these pdfs|this document)\b")
    if not attached and matches(r"\b(?:code|script|function|program)\b.*\b(?:creates?|generates?|reads?|writes?|parses?)\b"):
        return "coding", ""
    if has_files and (matches(r"\b(?:pdfs?|files?|documents?|page \d+|chapter \d+|passage \d+)\b")
                      or matches(r"^(?:summari[sz]e|compare them|extract|make revision notes|create revision notes)")):
        docs = True
    if docs:
        return ("agent" if matches(r"\b(?:calculate|compute|multiply|subtract|add up|average|total|difference in|then double)\b") else "rag"), ""
    if clock_request(q):
        return "general", ""
    if previous and previous.image and matches(r"^(?:make (?:it|this|the)|change (?:it|the)|add |remove |turn it|another version|try again|more realistic|now (?:make|add))"):
        return "variation", ""
    if (is_image_request(q) or matches(r"^(?:i want (?:you to )?(?:create |generate )?|i need )(?:an? )?(?:image|photo|picture|poster|illustration|logo) of\b")) and not matches(r"\b(?:how to|code to|python script|image prompt)\b"):
        return "image", ""
    if matches(r"^/ticket(?:\s|$)|\b(?:chat statistics|how many (?:messages|chats|conversations)|count my (?:messages|chats))\b"):
        return "agent", ""
    model = matches(r"\b(?:chatgpt|gpt|gemini|gemeni|claude|llama|mistral|qwen|deepseek|grok|openai|anthropic|ai model|llm)(?=\b|\d)")
    if model and matches(r"\b(?:parameters?|params?|weights|specs|specifications|context (?:size|length|window)|"
                         r"benchmarks?|pricing|prices?|available|released?|launched?|exists?|latest|vs|versus|compare)\b"):
        if not matches(r"\b(?:write|build|fix|debug|implement|create)\b.*\b(?:function|script|code|program)\b"):
            return "web", ""
    if matches(r"\b(?:teach me|help me learn|learn .+ from scratch|explain .+ simply)\b"):
        return "learning", ""
    if matches(r"\b(?:write|build|fix|debug|implement|create)\b.*\b(?:app|function|website|script|algorithm|code|program)\b"):
        return "coding", ""
    if matches(r"\b(?:search (?:the )?(?:web|internet|online)|look up|latest news|breaking news|today.?s news|weather (?:in|for|today)|stock price|live score|current price|latest version)\b") or (
        matches(r"\b(?:today|right now|current|currently|latest|yesterday|tomorrow|as of now|recent|live)\b")
        and matches(r"\b(?:what|who|when|where|happened|news|price|rate|score|events?|updates?|version|forecast|president|release)\b")
    ):
        return "web", ""
    mode = choose_mode(text, previous=previous.response_mode.name if previous and previous.response_mode else None)
    if has_files and (not previous or (previous.role == "assistant" and not previous.response_mode and not previous.image)):
        if matches(r"\b(?:it|that|those|they|them|its|their|more details|the author)\b|^(?:when|where|who|which|how much|what is the)\b"):
            return "rag", ""
    return mode, ""


def refine_style(model, text):
    """Only ambiguous answer styles may be inferred by the model, never tools."""
    if not re.match(r"^(?:help me with|can you help me with|i need help with|guide me through)\s+.{4,240}$", text, re.I):
        return "general"
    try:
        result = model.generate_reply(
            history=[{"role": "user", "content": "Classify the following request. Return one word only: "
                      "coding, learning, creative, interview, math or general.\nRequest: " + text}],
            allow_math=False, temperature=0, max_new_tokens=24)
        label = result["reply"].strip().lower()
        if label in {"coding", "learning", "creative", "interview", "math"}:
            return label
    except (ValueError, RuntimeError, OSError):
        pass
    return "general"
