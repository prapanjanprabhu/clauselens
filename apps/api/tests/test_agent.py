"""The loop is driven by a scripted model; the tools and verifier are real."""

import asyncio
import json

from app.services import llm

from .conftest import session
from .files import pdf
from .test_documents import ready

CONTRACT = [
    "1. Liability. The liability cap is set out in clause 2.",
    "2. Cap. The total liability shall not exceed AED 100,000 per year.",
    "3. Notice. Either party may give thirty days notice.",
]


def call(number, name, arguments):
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return {"id": f"c{number}", "type": "function", "function": {"name": name, "arguments": raw}}


def script(monkeypatch, rounds, log):
    """Each item is a list of tool calls, or the final answer text."""

    async def fake(messages, tools=None):
        log.append({"messages": list(messages), "tools": tools})
        step = rounds[min(len(log), len(rounds)) - 1]
        if isinstance(step, str) or tools is None:
            yield "text", step if isinstance(step, str) else "I could not finish checking."
        else:
            yield "tool_calls", step

    monkeypatch.setattr(llm, "stream_chat", fake)


def research(client, monkeypatch, rounds):
    log: list = []
    script(monkeypatch, rounds, log)
    document = ready(client, "c.pdf", pdf([CONTRACT]))["id"]
    conversation = client.post("/api/conversations", json={"document_ids": [document]}, headers=session()).json()["id"]
    url = f"/api/conversations/{conversation}/messages"
    client.post(url + "/stream", json={"content": "What is the cap?", "research": True}, headers=session())
    return client.get(url, headers=session()).json()[1], log


def tool_replies(log):
    return [json.loads(m["content"]) for m in log[-1]["messages"] if m["role"] == "tool"]


def test_several_rounds_of_real_tools_then_a_verified_answer(client, monkeypatch):
    answer, log = research(
        client,
        monkeypatch,
        [
            [call(1, "list_clauses", {"document_id": "D1"})],
            [call(2, "get_section", {"document_id": "D1", "section_id": "s1"}),
             call(3, "search_document", {"query": "liability cap", "document_ids": ["D1"]})],
            'The cap is AED 100,000. <cite doc="D1">shall not exceed AED 100,000 per year</cite>',
        ],
    )
    assert len(log) == 3 and answer["status"] == "complete"
    listed, section, found = tool_replies(log)
    assert [c["number"] for c in listed["clauses"]] == ["1", "2", "3"]
    assert "AED 100,000" in section["text"]
    assert found["passages"][0]["document_id"] == "D1"
    assert [s["type"] for s in answer["segments"]] == ["tool", "tool", "tool", "text", "citation"]
    assert answer["coverage"][0]["complete"]


def test_bad_tool_calls_get_structured_errors_and_the_loop_continues(client, monkeypatch):
    bad = [
        call(1, "delete_everything", {}),
        call(2, "get_section", "{not json"),
        call(3, "search_document", {"query": "cap"}),
        call(4, "list_clauses", {"document_id": "D9"}),
    ]
    more = [
        call(5, "get_section", {"document_id": "D1", "section_id": "s99"}),
        call(6, "list_clauses", {"document_id": "D1", "extra": 1}),
    ]
    answer, log = research(client, monkeypatch, [bad, more, "I couldn't find supporting evidence."])
    errors = [r.get("error") for r in tool_replies(log)]
    assert errors == ["unknown_tool", "invalid_arguments", "invalid_arguments", "unknown_document",
                      "unknown_section", "invalid_arguments"]
    assert not any(s["ok"] for s in answer["segments"] if s["type"] == "tool")
    assert answer["status"] == "complete"


def test_hard_round_limit_forces_an_answer(client, monkeypatch):
    forever = [call(1, "list_clauses", {"document_id": "D1"})]
    answer, log = research(client, monkeypatch, [forever])
    assert len(log) == 6 and log[-1]["tools"] is None
    types = [s["type"] for s in answer["segments"]]
    assert types.count("tool") == 5 and "notice" in types
    assert answer["segments"][-1]["text"] == "I could not finish checking."


def test_too_many_calls_in_one_round_are_skipped_but_answered(client, monkeypatch):
    many = [call(i, "list_clauses", {"document_id": "D1"}) for i in range(6)]
    _, log = research(client, monkeypatch, [many, "Done."])
    errors = [r.get("error") for r in tool_replies(log)]
    assert errors == [None] * 4 + ["too_many_calls"] * 2


def assemble(*deltas):
    calls: dict = {}
    for delta in deltas:
        llm._merge_call(calls, delta)
    return [(c["id"], c["function"]["name"], c["function"]["arguments"]) for _, c in sorted(calls.items())]


def test_parallel_calls_without_an_index_stay_separate():
    # the shape Gemini really sends: whole calls, distinct ids, no index
    assert assemble(
        {"id": "a", "function": {"name": "get_section", "arguments": '{"x":1}'}},
        {"id": "b", "function": {"name": "get_section", "arguments": '{"x":2}'}},
    ) == [("a", "get_section", '{"x":1}'), ("b", "get_section", '{"x":2}')]


def test_fragmented_calls_with_an_index_are_joined():
    assert assemble(
        {"index": 0, "id": "a", "function": {"name": "list_clauses", "arguments": '{"doc'}},
        {"index": 0, "function": {"arguments": '":1}'}},
    ) == [("a", "list_clauses", '{"doc":1}')]
