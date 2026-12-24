"""Run one answer as a background task and persist it as it grows.

The task is independent of the HTTP connection: a reload does not lose the
answer, and Stop cancels the task, which closes the upstream model request.
"""

import asyncio
import logging
import time

from sqlalchemy import update

from ..database import new_session
from ..models import Message
from . import agent, answering, llm
from .answer_parser import AnswerParser

log = logging.getLogger(__name__)
SAVE_EVERY_SECONDS = 0.5
ANSWER_TIMEOUT_SECONDS = 150
HISTORY_MESSAGES = 6


class Generation:
    def __init__(self, message_id: str, owner: str):
        self.message_id = message_id
        self.owner = owner
        self.queue: asyncio.Queue = asyncio.Queue()
        self.segments: list[dict] = []
        self.coverage: list[dict] = []
        self.task: asyncio.Task | None = None
        self.saved_at = 0.0

    def emit(self, event: str, data: dict) -> None:
        self.queue.put_nowait((event, data))

    def add_text(self, text: str) -> None:
        if self.segments and self.segments[-1]["type"] == "text":
            self.segments[-1]["text"] += text
        else:
            self.segments.append({"type": "text", "text": text})
        self.emit("delta", {"text": text})

    async def save(self, status: str = "streaming", error: str | None = None) -> None:
        self.saved_at = time.monotonic()
        values = {"segments": [dict(s) for s in self.segments], "coverage": self.coverage,
                  "status": status, "error": error}

        def write() -> None:
            with new_session() as db:
                db.execute(update(Message).where(Message.id == self.message_id).values(**values))
                db.commit()

        await asyncio.to_thread(write)


running: dict[str, Generation] = {}


def is_busy(owner: str) -> bool:
    return any(g.owner == owner for g in running.values())


async def _handle(generation: Generation, event: tuple, scope) -> None:
    kind = event[0]
    if kind == "text":
        generation.add_text(event[1])
    elif kind == "inline":
        generation.add_text(await asyncio.to_thread(answering.check_inline, *event[1:], scope))
    else:
        segment = await asyncio.to_thread(answering.check_quote, event[1], event[2], scope)
        generation.segments.append(segment)
        generation.emit(segment["type"], segment)


async def _research(generation: Generation, scope, history: list[dict], question: str) -> None:
    parser = AnswerParser()

    async def on_text(value: str) -> None:
        for event in parser.feed(value):
            await _handle(generation, event, scope)
        if time.monotonic() - generation.saved_at > SAVE_EVERY_SECONDS:
            await generation.save()

    async def on_round_end() -> None:
        nonlocal parser
        for event in parser.finish():
            await _handle(generation, event, scope)
        parser = AnswerParser()

    async def on_tool(segment: dict) -> None:
        generation.segments.append(segment)
        generation.emit("tool", segment)
        await generation.save()

    async def on_notice(text: str) -> None:
        segment = {"type": "notice", "text": text}
        generation.segments.append(segment)
        generation.emit("notice", segment)

    generation.emit("status", {"message": "Researching the documents"})
    generation.coverage = await agent.research(
        scope, history[-HISTORY_MESSAGES:], question, llm.stream_chat, on_text, on_round_end, on_tool, on_notice
    )
    generation.emit("coverage", {"documents": generation.coverage})
    if not any(s["type"] in ("text", "citation") for s in generation.segments):
        raise llm.LLMError("The AI service returned an empty answer. Please try again.")


async def _answer(generation: Generation, document_ids: list[str], history: list[dict], question: str,
                  research: bool) -> None:
    generation.emit("status", {"message": "Searching the documents"})
    scope = await asyncio.to_thread(answering.load_scope, generation.owner, document_ids)
    if not scope:
        raise llm.LLMError("None of this conversation's documents are available any more.")
    if research:
        await _research(generation, scope, history, question)
        return
    # Include the previous question so that follow-ups like "and the notice period?" retrieve well.
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    context, coverage = await asyncio.to_thread(answering.build_context, f"{question} {previous}", scope)
    generation.coverage = coverage
    generation.emit("coverage", {"documents": coverage})
    generation.emit("status", {"message": "Writing the answer"})

    messages = [
        {"role": "system", "content": answering.SYSTEM_PROMPT},
        *history[-HISTORY_MESSAGES:],
        {"role": "user", "content": f"{context}\n\nQuestion: {question}"},
    ]
    parser = AnswerParser()
    async for kind, value in llm.stream_chat(messages):
        if kind != "text":
            continue
        for event in parser.feed(value):
            await _handle(generation, event, scope)
        if time.monotonic() - generation.saved_at > SAVE_EVERY_SECONDS:
            await generation.save()
    for event in parser.finish():
        await _handle(generation, event, scope)
    if not generation.segments:
        raise llm.LLMError("The AI service returned an empty answer. Please try again.")


async def _run(generation: Generation, *args) -> None:
    status, error = "complete", None
    try:
        await asyncio.wait_for(_answer(generation, *args), ANSWER_TIMEOUT_SECONDS)
    except asyncio.CancelledError:
        status = "cancelled"
    except TimeoutError:
        status, error = "error", "The answer took too long and was stopped."
    except llm.LLMError as failure:
        status, error = "error", str(failure)
    except Exception as failure:
        log.error("generation failed: %s", type(failure).__name__)
        status, error = "error", "Something went wrong while answering."
    try:
        await generation.save(status, error)
    finally:
        running.pop(generation.message_id, None)
        if error:
            generation.emit("error", {"message": error})
        generation.emit("done", {"status": status})


def start(message_id: str, owner: str, document_ids: list[str], history: list[dict], question: str,
          research: bool = False) -> Generation:
    generation = Generation(message_id, owner)
    running[message_id] = generation
    generation.task = asyncio.create_task(_run(generation, document_ids, history, question, research))
    return generation


async def cancel(message_id: str) -> None:
    generation = running.get(message_id)
    if generation and generation.task:
        generation.task.cancel()
        await asyncio.wait([generation.task])


def mark_interrupted() -> None:
    """Answers that were streaming when the server stopped keep their partial text."""
    with new_session() as db:
        db.execute(
            update(Message)
            .where(Message.status == "streaming")
            .values(status="error", error="The server restarted before this answer finished.")
        )
        db.commit()
