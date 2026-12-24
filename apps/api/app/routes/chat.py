import asyncio
import json
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db, new_session
from ..models import Conversation, Message
from ..schemas import ConversationIn, ConversationOut, MessageOut, QuestionIn
from ..security import session_owner
from ..services import generation
from .documents import owned_document

router = APIRouter(prefix="/api", tags=["chat"])

QUESTIONS_PER_MINUTE = 10
_recent: dict[str, deque] = defaultdict(deque)


def _rate_limit(owner: str) -> None:
    now, times = time.monotonic(), _recent[owner]
    while times and now - times[0] > 60:
        times.popleft()
    if len(times) >= QUESTIONS_PER_MINUTE:
        raise HTTPException(429, "Too many questions in a minute. Please wait a moment.")
    times.append(now)


def owned_conversation(conversation_id: str, owner: str, db: Session) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.owner != owner:
        raise HTTPException(404, "Conversation not found.")
    return conversation


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(body: ConversationIn, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    ids = list(dict.fromkeys(body.document_ids))
    for document_id in ids:
        if owned_document(document_id, owner, db).status != "ready":
            raise HTTPException(409, "A selected document is not ready yet.")
    conversation = Conversation(owner=owner, document_ids=ids, title=body.title[:120])
    db.add(conversation)
    db.commit()
    return conversation


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    query = select(Conversation).where(Conversation.owner == owner).order_by(Conversation.created_at.desc())
    return list(db.scalars(query))


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(conversation_id: str, owner: str = Depends(session_owner), db: Session = Depends(get_db)):
    owned_conversation(conversation_id, owner, db)
    query = select(Message).where(Message.conversation_id == conversation_id).order_by(Message.position)
    return list(db.scalars(query))


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _prepare(conversation_id: str, owner: str, question: str):
    with new_session() as db:
        conversation = owned_conversation(conversation_id, owner, db)
        rows = list(
            db.scalars(
                select(Message).where(Message.conversation_id == conversation_id).order_by(Message.position)
            )
        )
        history = [
            {"role": m.role, "content": "".join(s.get("text", "") for s in m.segments)}
            for m in rows
            if m.role == "user" or m.status == "complete"
        ]
        position = len(rows)
        db.add(Message(conversation_id=conversation_id, position=position, role="user",
                       status="complete", segments=[{"type": "text", "text": question}]))
        answer = Message(conversation_id=conversation_id, position=position + 1, role="assistant",
                         status="streaming", segments=[])
        db.add(answer)
        db.commit()
        return answer.id, list(conversation.document_ids), history


@router.post("/conversations/{conversation_id}/messages/stream")
async def ask(conversation_id: str, body: QuestionIn, owner: str = Depends(session_owner)):
    question = body.content.strip()
    if not question:
        raise HTTPException(422, "Type a question first.")
    if generation.is_busy(owner):
        raise HTTPException(409, "An answer is already being written. Stop it or wait for it to finish.")
    _rate_limit(owner)
    message_id, document_ids, history = await asyncio.to_thread(_prepare, conversation_id, owner, question)
    job = generation.start(message_id, owner, document_ids, history, question, body.research)

    async def events():
        yield _sse("start", {"message_id": message_id})
        while True:
            try:
                event, data = await asyncio.wait_for(job.queue.get(), timeout=10)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield _sse(event, data)
            if event == "done":
                return

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/messages/{message_id}/cancel", response_model=MessageOut)
async def cancel_message(message_id: str, owner: str = Depends(session_owner)):
    def load() -> Message:
        with new_session() as db:
            message = db.get(Message, message_id)
            if message is None:
                raise HTTPException(404, "Message not found.")
            owned_conversation(message.conversation_id, owner, db)
            return message

    await asyncio.to_thread(load)  # ownership check before touching the task
    await generation.cancel(message_id)
    return await asyncio.to_thread(load)
