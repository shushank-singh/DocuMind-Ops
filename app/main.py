import hashlib
import time
import uuid
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent_service import run_agent
from app.database import Conversation, Message, RequestLog, get_db, init_db
from app.llm_service import llm_service
from app.ops_service import rate_limiter, response_cache
from app.rag_service import rag_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="DocuMind Ops", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


def generate_placeholder_reply(user_message: str) -> str:
    
    return (
        f"[Phase 1 Echo] I received your message: '{user_message}'. "
        "In Phase 2, we will replace this with a real Transformer/LLM!"
    )


SESSION_COOKIE = "documind_uid"
NICK_COOKIE = "documind_nick"


def get_session_id(request: Request) -> tuple[str, bool]:
    """Return (session_id, is_new) from cookie or generate a new one."""
    sid = request.cookies.get(SESSION_COOKIE)
    if sid:
        return sid, False
    return uuid.uuid4().hex, True


@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def home(request: Request, chat_id: int | None = None, db: Session = Depends(get_db)):
    sid, is_new = get_session_id(request)
    nickname = request.cookies.get(NICK_COOKIE, "")
    conversations = (
        db.query(Conversation)
        .filter(Conversation.session_id == sid)
        .order_by(Conversation.created_at.desc())
        .all()
    )

    active_chat = None
    messages = []
    if chat_id is not None:
        active_chat = (
            db.query(Conversation)
            .filter(Conversation.id == chat_id, Conversation.session_id == sid)
            .first()
        )
    if not active_chat and conversations:
        active_chat = conversations[0]
    if not active_chat:
        active_chat = Conversation(session_id=sid, title="New Chat")
        db.add(active_chat)
        db.commit()
        db.refresh(active_chat)
        conversations = [active_chat]

    if active_chat:
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == active_chat.id)
            .order_by(Message.created_at.asc())
            .all()
        )

    resp = templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "conversations": conversations,
            "active_chat": active_chat,
            "messages": messages,
            "doc_chunks": rag_service.chunk_count(active_chat.id) if active_chat else 0,
            "nickname": nickname,
        },
    )
    if is_new:
        resp.set_cookie(SESSION_COOKIE, sid, httponly=True, max_age=60 * 60 * 24 * 365, samesite="lax")
    return resp


@app.post("/profile/connect")
def connect_profile(
    request: Request,
    nickname: str = Form(...),
    pin: str = Form(...),
    db: Session = Depends(get_db),
):
    clean_nick = nickname.strip().lower()
    clean_pin = pin.strip()
    if not clean_nick or len(clean_pin) != 4 or not clean_pin.isdigit():
        return RedirectResponse(url="/", status_code=303)

    profile_hash = hashlib.sha256(f"{clean_nick}:{clean_pin}".encode("utf-8")).hexdigest()[:24]
    profile_sid = f"profile_{profile_hash}"

    old_sid = request.cookies.get(SESSION_COOKIE)
    if old_sid and not old_sid.startswith("profile_") and old_sid != profile_sid:
        db.query(Conversation).filter(Conversation.session_id == old_sid).update(
            {"session_id": profile_sid}
        )
        db.commit()

    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(SESSION_COOKIE, profile_sid, httponly=True, max_age=60 * 60 * 24 * 365, samesite="lax")
    resp.set_cookie(NICK_COOKIE, nickname.strip()[:30], httponly=True, max_age=60 * 60 * 24 * 365, samesite="lax")
    return resp


@app.post("/chats/new")
def create_chat(request: Request, db: Session = Depends(get_db)):
    sid, is_new = get_session_id(request)
    chat = Conversation(session_id=sid, title="New Chat")
    db.add(chat)
    db.commit()
    db.refresh(chat)
    resp = RedirectResponse(url=f"/?chat_id={chat.id}", status_code=303)
    if is_new:
        resp.set_cookie(SESSION_COOKIE, sid, httponly=True, max_age=60 * 60 * 24 * 30, samesite="lax")
    return resp


@app.post("/chats/{chat_id}/delete")
def delete_chat(request: Request, chat_id: int, db: Session = Depends(get_db)):
    sid, _ = get_session_id(request)
    chat = db.query(Conversation).filter(Conversation.id == chat_id, Conversation.session_id == sid).first()
    if chat:
        db.delete(chat)
        db.commit()
    return RedirectResponse(url="/", status_code=303)


@app.post("/chats/{chat_id}/regenerate")
def regenerate_last(
    request: Request,
    chat_id: int,
    temperature: float = Form(0.7),
    top_p: float = Form(0.9),
    max_new_tokens: int = Form(1024),
    db: Session = Depends(get_db),
):
    sid, _ = get_session_id(request)
    chat = db.query(Conversation).filter(Conversation.id == chat_id, Conversation.session_id == sid).first()
    if not chat:
        return RedirectResponse(url="/", status_code=303)
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == chat_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    if not messages:
        return RedirectResponse(url=f"/?chat_id={chat_id}", status_code=303)

    if messages[-1].role == "assistant":
        db.delete(messages[-1])
        db.commit()
        messages = messages[:-1]

    history = [{"role": m.role, "content": m.content} for m in messages]
    if history:
        result = llm_service.generate_reply(
            history=history,
            temperature=temperature,
            top_p=top_p,
            max_new_tokens=max_new_tokens,
        )
        db.add(Message(conversation_id=chat_id, role="assistant", content=result["reply"]))
        db.commit()

    return RedirectResponse(url=f"/?chat_id={chat_id}", status_code=303)


@app.post("/documents/upload")
async def upload_document(file: UploadFile = File(...), chat_id: int | None = Form(None)):
    raw_bytes = await file.read()
    rag_service.add_document(file.filename or "document.txt", raw_bytes, chat_id=chat_id or 0)
    target = f"/?chat_id={chat_id}" if chat_id else "/"
    return RedirectResponse(url=target, status_code=303)


@app.post("/chats/{chat_id}/send")
async def send_message(
    request: Request,
    chat_id: int,
    content: str = Form(...),
    temperature: float = Form(0.7),
    top_p: float = Form(0.9),
    max_new_tokens: int = Form(1024),
    mode: str = Form("chat"),
    use_rag: bool = Form(False),
    use_agent: bool = Form(False),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again in a minute.")

    sid, is_new = get_session_id(request)
    wants_json = "application/json" in request.headers.get("accept", "")
    chat = db.query(Conversation).filter(Conversation.id == chat_id, Conversation.session_id == sid).first()
    if not chat:
        chat = Conversation(session_id=sid, title="New Chat")
        db.add(chat)
        db.commit()
        db.refresh(chat)
        chat_id = chat.id

    clean_text = content.strip()
    if not clean_text:
        if wants_json:
            return JSONResponse({"error": "Message cannot be empty."}, status_code=400)
        return RedirectResponse(url=f"/?chat_id={chat_id}", status_code=303)

    if chat.title == "New Chat":
        chat.title = clean_text[:40]

    past_messages = (
        db.query(Message)
        .filter(Message.conversation_id == chat_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    if file and file.filename:
        raw_bytes = await file.read()
        if raw_bytes:
            rag_service.add_document(file.filename, raw_bytes, chat_id=chat_id)
            use_rag = True

    use_agent = use_agent or (mode == "agent")
    use_rag = use_rag or (mode == "rag")
    chat_chunks = rag_service.chunk_count(chat_id)
    resolved_mode = "agent" if use_agent else ("rag" if use_rag and chat_chunks else "chat")
    start_time = time.perf_counter()
    cached_hit = False

    cached_result = response_cache.get(resolved_mode, clean_text) if not (file and file.filename) else None
    try:
        if cached_result is not None:
            result = cached_result
            cached_hit = True
        elif use_agent:
            result = run_agent(clean_text, db=db, temperature=temperature, max_new_tokens=max_new_tokens)
            response_cache.set(resolved_mode, clean_text, result)
        else:
            history = [{"role": m.role, "content": m.content} for m in past_messages]

            prompt_content = clean_text
            if use_rag and chat_chunks:
                hits = rag_service.search(clean_text, chat_id=chat_id, top_k=3)
                context_block = "\n".join(f"[{h['source']} | score={h['score']}] {h['text']}" for h in hits)
                prompt_content = f"Use this context to answer:\n{context_block}\n\nQuestion: {clean_text}"

            history.append({"role": "user", "content": prompt_content})

            result = llm_service.generate_reply(
                history=history,
                temperature=temperature,
                top_p=top_p,
                max_new_tokens=max_new_tokens,
            )
            response_cache.set(resolved_mode, clean_text, result)
    except Exception as exc:
        if wants_json:
            return JSONResponse({"error": str(exc)}, status_code=500)
        raise

    latency_ms = round((time.perf_counter() - start_time) * 1000, 1)

    user_msg = Message(conversation_id=chat_id, role="user", content=clean_text)
    assistant_msg = Message(
        conversation_id=chat_id,
        role="assistant",
        content=result["reply"],
    )
    log_entry = RequestLog(
        mode=resolved_mode,
        prompt=clean_text,
        input_tokens=result["input_tokens"],
        output_tokens=result["output_tokens"],
        latency_ms=latency_ms,
        cached=cached_hit,
    )

    db.add_all([user_msg, assistant_msg, log_entry])
    db.commit()

    if wants_json:
        resp = JSONResponse({"reply": result["reply"], "title": chat.title, "chat_id": chat.id})
    else:
        resp = RedirectResponse(url=f"/?chat_id={chat_id}", status_code=303)
    if is_new:
        resp.set_cookie(SESSION_COOKIE, sid, httponly=True, max_age=60 * 60 * 24 * 30, samesite="lax")
    return resp


class AskRequest(BaseModel):
    question: str
    temperature: float = 0.7
    max_new_tokens: int = 1024


@app.post("/api/ask")
def api_ask(request: Request, body: AskRequest):
    """Public JSON API endpoint so external apps (like Learning Platform) can use DocuMind Ops."""
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")

    clean_q = body.question.strip()
    if not clean_q:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    cached = response_cache.get("api", clean_q)
    if cached is not None:
        return JSONResponse({"reply": cached["reply"], "cached": True})

    result = llm_service.generate_reply(
        history=[{"role": "user", "content": clean_q}],
        temperature=body.temperature,
        max_new_tokens=body.max_new_tokens,
    )
    response_cache.set("api", clean_q, result)
    return JSONResponse({"reply": result["reply"], "cached": False})
