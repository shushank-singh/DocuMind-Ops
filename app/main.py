from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.agent_service import run_agent
from app.database import Conversation, Message, get_db, init_db
from app.llm_service import llm_service
from app.rag_service import rag_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="DocuMind Ops", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


def generate_placeholder_reply(user_message: str) -> str:
    
    return (
        f"[Phase 1 Echo] I received your message: '{user_message}'. "
        "In Phase 2, we will replace this with a real Transformer/LLM!"
    )


@app.get("/", response_class=HTMLResponse)
def home(request: Request, chat_id: int | None = None, db: Session = Depends(get_db)):
    conversations = db.query(Conversation).order_by(Conversation.created_at.desc()).all()

    active_chat = None
    messages = []
    if chat_id is not None:
        active_chat = db.query(Conversation).filter(Conversation.id == chat_id).first()
    elif conversations:
        active_chat = conversations[0]

    if active_chat:
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == active_chat.id)
            .order_by(Message.created_at.asc())
            .all()
        )

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "conversations": conversations,
            "active_chat": active_chat,
            "messages": messages,
            "doc_chunks": len(rag_service.chunks),
        },
    )


@app.post("/chats/new")
def create_chat(db: Session = Depends(get_db)):
    chat = Conversation(title="New Chat")
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return RedirectResponse(url=f"/?chat_id={chat.id}", status_code=303)


@app.post("/documents/upload")
async def upload_document(file: UploadFile = File(...), chat_id: int | None = Form(None)):
    raw_bytes = await file.read()
    rag_service.add_document(file.filename or "document.txt", raw_bytes)
    target = f"/?chat_id={chat_id}" if chat_id else "/"
    return RedirectResponse(url=target, status_code=303)


@app.post("/chats/{chat_id}/send")
def send_message(
    chat_id: int,
    content: str = Form(...),
    temperature: float = Form(0.7),
    top_p: float = Form(0.9),
    max_new_tokens: int = Form(150),
    use_rag: bool = Form(False),
    use_agent: bool = Form(False),
    db: Session = Depends(get_db),
):
    chat = db.query(Conversation).filter(Conversation.id == chat_id).first()
    if not chat:
        return RedirectResponse(url="/", status_code=303)

    clean_text = content.strip()
    if not clean_text:
        return RedirectResponse(url=f"/?chat_id={chat_id}", status_code=303)

    if chat.title == "New Chat":
        chat.title = clean_text[:40]

    past_messages = (
        db.query(Message)
        .filter(Message.conversation_id == chat_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    if use_agent:
        result = run_agent(clean_text, db=db, temperature=temperature, max_new_tokens=max_new_tokens)
    else:
        history = [{"role": m.role, "content": m.content} for m in past_messages]

        prompt_content = clean_text
        if use_rag and rag_service.chunks:
            hits = rag_service.search(clean_text, top_k=3)
            context_block = "\n".join(f"[{h['source']} | score={h['score']}] {h['text']}" for h in hits)
            prompt_content = f"Use this context to answer:\n{context_block}\n\nQuestion: {clean_text}"

        history.append({"role": "user", "content": prompt_content})

        result = llm_service.generate_reply(
            history=history,
            temperature=temperature,
            top_p=top_p,
            max_new_tokens=max_new_tokens,
        )

    user_msg = Message(conversation_id=chat_id, role="user", content=clean_text)
    assistant_msg = Message(
        conversation_id=chat_id,
        role="assistant",
        content=f"{result['reply']}\n\n[Tokens: {result['input_tokens']} in / {result['output_tokens']} out]",
    )

    db.add_all([user_msg, assistant_msg])
    db.commit()
    return RedirectResponse(url=f"/?chat_id={chat_id}", status_code=303)
