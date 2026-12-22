"""Stream plain chat replies as newline-delimited JSON over a POST response."""
import asyncio
import json
import threading
import time

from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.database import Conversation, Message, RequestLog, ResponseMode
from app.llm_service import llm_service
from app.ops_service import request_owner


def save_reply(bind, sid, chat_id, question, result, start, mode):
    # Streaming outlives the request dependency on some FastAPI versions.
    with Session(bind=bind) as db:
        chat = db.query(Conversation).filter_by(id=chat_id, session_id=sid).first()
        if not chat:
            raise RuntimeError("Chat no longer exists.")
        if chat.title == "New Chat":
            chat.title = question[:40]
        db.add_all([
            Message(conversation_id=chat_id, role="user", content=question),
            Message(conversation_id=chat_id, role="assistant", content=result["reply"],
                    response_mode=ResponseMode(name=mode)),
            RequestLog(owner=request_owner(sid), mode=mode, prompt=question, input_tokens=result["input_tokens"],
                       output_tokens=result["output_tokens"], cached=False,
                       latency_ms=round((time.perf_counter() - start) * 1000, 1)),
        ])
        title = chat.title
        db.commit()
        return {"chat_id": chat_id, "title": title, "reply": result["reply"], "response_mode": mode,
                "model_label": result.get("model_label")}


def stream_chat(bind, sid, chat_id, history, start, **options):
    async def events():
        queue = asyncio.Queue()
        loop = asyncio.get_running_loop()
        stopped = threading.Event()

        def send(event):
            if not stopped.is_set():
                loop.call_soon_threadsafe(queue.put_nowait, event)

        def generate():
            try:
                result = llm_service.stream_reply(
                    history, lambda text: send({"delta": text}), stopped, **options,
                )
                send({"result": result})
            except Exception as exc:
                message = ("Rate limit reached. Wait a minute and retry."
                           if str(exc).startswith("Cloud API 429") else
                           "The reply was interrupted. Please retry.")
                send({"error": message})

        task = asyncio.create_task(asyncio.to_thread(generate))
        try:
            while True:
                event = await queue.get()
                if "result" in event:
                    try:
                        data = await run_in_threadpool(save_reply, bind, sid, chat_id,
                                                       history[-1]["content"], event["result"], start,
                                                       options["response_mode"])
                        data["recalled"] = len((options.get("profile") or {}).get("earlier_user_messages", []))
                        data["generation"] = {k: options[k] for k in ("temperature", "top_p", "max_new_tokens")}
                        event = {"done": data}
                    except Exception:
                        event = {"error": "Could not save the reply. Refresh the chat and retry."}
                yield json.dumps(event, ensure_ascii=False) + "\n"
                if "delta" not in event:
                    return
        finally:
            stopped.set()
            task.cancel()

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
