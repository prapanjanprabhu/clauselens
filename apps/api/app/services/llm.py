"""Streaming client for any OpenAI-compatible chat completions API."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)
RETRY_STATUSES = {429, 500, 502, 503, 504}
RETRY_DELAYS = (1.5, 4.0)


class LLMError(Exception):
    """The message is safe to show the user."""


def _friendly(status: int) -> str:
    if status == 429:
        return "The AI service's rate limit was reached. Wait a minute and try again."
    if status in (401, 403):
        return "The AI service rejected the server's API key."
    if status >= 500:
        return "The AI service is busy or unavailable. Please try again."
    return f"The AI service refused the request ({status})."


async def stream_chat(messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[tuple]:
    """Yield ("text", str) as it arrives, then ("tool_calls", list) if any.

    Tool calls keep provider fields (Gemini's thought signature) because they
    must be sent back unchanged on the next round.
    """
    settings = get_settings()
    if not settings.llm_api_key or not settings.llm_model:
        raise LLMError("The AI service is not configured on this server.")
    body = {"model": settings.llm_model, "messages": messages, "stream": True, "temperature": 0.1}
    if tools:
        body["tools"] = tools
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {settings.llm_api_key.strip()}"}

    started = False  # once output has been passed on, a retry would repeat it
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=15)) as client:
                async with client.stream("POST", url, headers=headers, json=body) as response:
                    if response.status_code != 200:
                        log.warning("LLM request failed with HTTP %s", response.status_code)
                        if response.status_code in RETRY_STATUSES and attempt < len(RETRY_DELAYS):
                            await asyncio.sleep(RETRY_DELAYS[attempt])
                            continue
                        raise LLMError(_friendly(response.status_code))
                    calls: dict[int, dict] = {}
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        for choice in json.loads(payload).get("choices", []):
                            delta = choice.get("delta") or {}
                            if delta.get("content"):
                                started = True
                                yield "text", delta["content"]
                            for call in delta.get("tool_calls") or []:
                                _merge_call(calls, call)
                    if calls:
                        for number, call in sorted(calls.items()):
                            call["id"] = call["id"] or f"call_{number}"
                        yield "tool_calls", [calls[i] for i in sorted(calls)]
                    return
        except (httpx.HTTPError, json.JSONDecodeError) as error:
            log.warning("LLM stream error: %s", type(error).__name__)
            if started or attempt >= len(RETRY_DELAYS):
                raise LLMError("The connection to the AI service was lost. Please try again.")
            await asyncio.sleep(RETRY_DELAYS[attempt])


def _merge_call(calls: dict[int, dict], delta: dict) -> None:
    """Assemble streamed tool calls.

    OpenAI splits one call across chunks and identifies it by "index". Gemini
    sends each parallel call whole, with its own id and no index, so a new id
    must always start a new call or their arguments get glued together.
    """
    index, call_id = delta.get("index"), delta.get("id")
    if index is None:
        index = max(calls, default=0)
    if call_id and calls.get(index, {}).get("id") not in (None, call_id):
        index = max(calls) + 1
    call = calls.setdefault(index, {"id": None, "type": "function", "function": {"name": "", "arguments": ""}})
    for key, value in delta.items():
        if key == "function":
            call["function"]["name"] = value.get("name") or call["function"]["name"]
            call["function"]["arguments"] += value.get("arguments") or ""
        elif key != "index" and value:
            call[key] = value
