"""Chat tests use a scripted model, so they are fast and deterministic."""

import asyncio
import json

from app.database import new_session
from app.models import Conversation, Message
from app.services import generation, llm
from app.services.answer_parser import AnswerParser
from app.services.chunker import chunk_blocks
from app.services.retrieval import select

from .conftest import session
from .files import pdf
from .test_documents import ready

OLD = ["The liability cap is AED 100,000 per year.", "Either party may give thirty days notice."]
NEW = ["The liability cap is AED 1,000,000 per year.", "Either party may give ninety days notice."]


def script(monkeypatch, *parts, seen=None):
    async def fake(messages, tools=None):
        if seen is not None:
            seen.extend(messages)
        for part in parts:
            yield "text", part

    monkeypatch.setattr(llm, "stream_chat", fake)


def converse(client, ids, question, who="a"):
    created = client.post("/api/conversations", json={"document_ids": ids}, headers=session(who))
    assert created.status_code == 201, created.text
    conversation = created.json()["id"]
    response = client.post(
        f"/api/conversations/{conversation}/messages/stream", json={"content": question}, headers=session(who)
    )
    events = []
    for block in response.text.split("\n\n"):
        if block.startswith("event: "):
            name, data = block.split("\n", 1)
            events.append((name[7:], json.loads(data[6:])))
    return conversation, events


def two_contracts(client):
    return [ready(client, "old.pdf", pdf([OLD]))["id"], ready(client, "new.pdf", pdf([NEW]))["id"]]


def test_each_quote_is_checked_against_its_own_document(client, monkeypatch):
    ids = two_contracts(client)
    seen = []
    script(
        monkeypatch,
        'Old cap. <cite doc="D1">liability cap is AED 100,000 per year</cite>\n\n',
        'New cap. <ci', 'te doc="D2">liability cap is AED 1,000,000 per year</cite>\n\n',
        # right words, wrong document; then an altered number; then an unknown document
        '<cite doc="D2">liability cap is AED 100,000 per year</cite>',
        '<cite doc="D1">liability cap is AED 500,000 per year</cite>',
        '<cite doc="D7">liability cap is AED 100,000 per year</cite>',
        seen=seen,
    )
    conversation, events = converse(client, ids, "What is the liability cap?")
    citations = [d for name, d in events if name == "citation"]
    assert [c["filename"] for c in citations] == ["old.pdf", "new.pdf"]
    assert sum(name == "rejected" for name, _ in events) == 3
    assert "500,000" not in json.dumps(events)
    assert events[-1] == ("done", {"status": "complete"})
    assert "AED 1,000,000" in seen[-1]["content"]

    stored = client.get(f"/api/conversations/{conversation}/messages", headers=session()).json()
    assert [m["role"] for m in stored] == ["user", "assistant"]
    assert [s["type"] for s in stored[1]["segments"]].count("citation") == 2
    assert all(c["complete"] for c in stored[1]["coverage"])


def test_unverified_quotation_marks_are_not_left_standing(client, monkeypatch):
    ids = two_contracts(client)
    script(monkeypatch, 'It says "liability is unlimited for all', ' claims" and the "cap" applies.')
    conversation, _ = converse(client, ids[:1], "Is liability unlimited?")
    stored = client.get(f"/api/conversations/{conversation}/messages", headers=session()).json()
    text = stored[1]["segments"][0]["text"]
    assert text == 'It says liability is unlimited for all claims [unverified wording] and the "cap" applies.'


def test_model_failure_is_reported_and_partial_text_kept(client, monkeypatch):
    async def failing(messages, tools=None):
        yield "text", "Partial answer. "
        raise llm.LLMError("The AI service is busy or unavailable. Please try again.")

    monkeypatch.setattr(llm, "stream_chat", failing)
    ids = two_contracts(client)
    conversation, events = converse(client, ids[:1], "Cap?")
    assert ("done", {"status": "error"}) in events
    stored = client.get(f"/api/conversations/{conversation}/messages", headers=session()).json()
    assert (stored[1]["status"], stored[1]["segments"][0]["text"]) == ("error", "Partial answer. ")


def test_stop_cancels_the_model_request_and_keeps_partial_text(client, monkeypatch):
    ids = two_contracts(client)
    closed = []

    async def endless(messages, tools=None):
        try:
            yield "text", "The cap is "
            await asyncio.sleep(60)
        finally:
            closed.append(True)

    monkeypatch.setattr(llm, "stream_chat", endless)
    with new_session() as db:
        conversation = Conversation(owner="o", document_ids=ids)
        db.add(conversation)
        db.flush()
        answer = Message(conversation_id=conversation.id, position=0, role="assistant", status="streaming")
        db.add(answer)
        db.commit()

    async def scenario():
        job = generation.start(answer.id, "o", [], [], "cap?")

        def scope(owner, document_ids):
            return [object()]

        monkeypatch.setattr(generation.answering, "load_scope", scope)
        monkeypatch.setattr(generation.answering, "build_context", lambda q, s: ("", []))
        while (await job.queue.get())[0] != "delta":
            pass
        await generation.cancel(answer.id)

    asyncio.run(scenario())
    with new_session() as db:
        stored = db.get(Message, answer.id)
        assert (stored.status, stored.segments) == ("cancelled", [{"type": "text", "text": "The cap is "}])
    assert closed == [True] and not generation.running


def test_conversations_are_private_and_removed_with_their_document(client, monkeypatch):
    ids = two_contracts(client)
    script(monkeypatch, "Fine.")
    conversation, _ = converse(client, ids, "Anything?")
    url = f"/api/conversations/{conversation}/messages"
    assert client.get(url, headers=session("b")).status_code == 404
    assert client.post(url + "/stream", json={"content": "hi"}, headers=session("b")).status_code == 404
    assert client.post("/api/conversations", json={"document_ids": ids}, headers=session("b")).status_code == 404
    message = client.get(url, headers=session()).json()[1]["id"]
    assert client.post(f"/api/messages/{message}/cancel", headers=session("b")).status_code == 404
    client.delete(f"/api/documents/{ids[0]}", headers=session())
    assert client.get(url, headers=session()).status_code == 404


class FakeBlock:
    def __init__(self, ordinal, text):
        self.ordinal, self.text, self.data, self.page_number = ordinal, text, {}, ordinal // 40 + 1


def test_retrieval_reaches_the_last_page_and_admits_partial_coverage():
    blocks = [FakeBlock(i, f"General provision number {i} about services and fees.") for i in range(6000)]
    blocks[-1] = FakeBlock(5999, "The escrow agent is Falcon Trustees Limited.")
    chunks = chunk_blocks(blocks)
    assert {b for c in chunks for b in c.blocks} == set(range(6000))
    chosen = select("Who is the escrow agent?", chunks, budget=20_000)
    assert len(chosen) < len(chunks)
    assert any("Falcon Trustees" in c.text for c in chosen)


def test_parser_holds_tags_split_across_deltas():
    parser = AnswerParser()
    events = []
    for ch in 'A < B. <cite doc="D1">exact words here</cite> End <cite doc="D1">cut off':
        events += parser.feed(ch)
    events += parser.finish()
    assert [e for e in events if e[0] == "cite"] == [("cite", "D1", "exact words here")]
    assert "".join(e[1] for e in events if e[0] == "text") == "A < B.  End "
