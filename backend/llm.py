"""LLM client for the version 1 chatbot (SPEC §6.2.4).

Two providers with the same interface, chosen by the LLM_PROVIDER setting:
    openai_compatible  an OpenAI-compatible chat-completions endpoint (for the study: OpenAI, gpt-4o-mini)
    fake               deterministic canned replies, no network (tests, end-to-end test, demos)

`provider.stream(messages, solution_code)` is an async generator. It yields Chunk objects: pieces of the
reply as they arrive, then one last Chunk with the token counts. It raises LLMError if the call fails.
`solution_code` is only used by the fake provider (so that one of its replies is a real full solution);
the real provider never sends it.

The API key lives in memory only. run.py calls set_api_key(); otherwise LLM_API_KEY is taken from the
environment, and removed from it at once so that child processes (the sandbox that runs participant code)
can never read it. The key is never written to disk, logged, sent to the browser or exported.
Requests contain only the prompt and the chat text: never the participant code (P07) or any identifier.
"""

import asyncio
import json
import os
import time
from dataclasses import dataclass

import httpx

from backend import config

MAX_RETRIES = 3  # on HTTP 429 or 5xx (SPEC §6.2.4)
RETRY_DELAYS_S = (1, 2, 4)
TEST_PROMPT = [{"role": "user", "content": "Reply with the single word OK."}]


@dataclass
class Chunk:
    text: str = ""  # a piece of the reply
    tokens_in: int | None = None  # only in the last chunk
    tokens_out: int | None = None


class LLMError(Exception):
    """The LLM call failed. The message is safe to log: it never contains the API key."""


# --- the API key (memory only) -------------------------------------------------------------------------

_api_key: str | None = os.environ.pop("LLM_API_KEY", "").strip() or None


def set_api_key(key: str) -> None:
    global _api_key
    _api_key = key.strip() or None


def has_api_key() -> bool:
    return _api_key is not None


def scrub(text: str) -> str:
    """Remove the API key from a text. Defence in depth: our error messages never include it anyway."""
    return text.replace(_api_key, "[API key]") if _api_key else text


# --- providers -------------------------------------------------------------------------------------------


class OpenAICompatibleProvider:
    """Streams a chat completion from an OpenAI-compatible endpoint (POST {LLM_BASE_URL}/chat/completions)."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, sleep=asyncio.sleep):
        self.transport = transport  # tests pass an httpx.MockTransport
        self.sleep = sleep  # tests pass a sleep that does not wait

    async def stream(self, messages: list[dict], solution_code: str | None = None):
        if _api_key is None:
            raise LLMError("No API key: start the app with run.py (it asks for the key).")
        body = {
            "model": config.LLM_MODEL,
            "messages": messages,
            "temperature": config.LLM_TEMPERATURE,
            "seed": config.LLM_SEED,
            "max_tokens": config.LLM_MAX_TOKENS,
            "stream": True,
            "stream_options": {"include_usage": True},  # the last chunk then carries the token counts
        }
        url = config.LLM_BASE_URL.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {_api_key}"}
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT_S, transport=self.transport) as client:
            for attempt in range(MAX_RETRIES + 1):
                try:
                    async with client.stream("POST", url, json=body, headers=headers) as response:
                        if response.status_code == 200:
                            async for chunk in read_stream(response):
                                yield chunk
                            return
                        error = await describe_error(response)
                except httpx.HTTPError as exc:  # no connection, timeout...: no retry (the problem timer is running)
                    raise LLMError(scrub(f"{type(exc).__name__} while calling {config.LLM_BASE_URL}")) from None
                retryable = response.status_code == 429 or response.status_code >= 500
                if not retryable or attempt == MAX_RETRIES:
                    raise LLMError(error)
                await self.sleep(RETRY_DELAYS_S[attempt])


async def read_stream(response: httpx.Response):
    """Parse the server-sent events of a streamed chat completion."""
    tokens_in = tokens_out = None
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if data == "[DONE]":
            break
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            raise LLMError("unreadable reply from the LLM server") from None
        if event.get("error"):
            raise LLMError(f"error in the stream ({(event['error'] or {}).get('code') or 'unknown'})")
        for choice in event.get("choices") or []:
            text = (choice.get("delta") or {}).get("content")
            if text:
                yield Chunk(text=text)
        usage = event.get("usage")
        if usage:
            tokens_in, tokens_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
    yield Chunk(tokens_in=tokens_in, tokens_out=tokens_out)


async def describe_error(response: httpx.Response) -> str:
    """'HTTP 429 (rate_limit_exceeded)'. Only the error code is kept: OpenAI's messages can quote part of the key."""
    await response.aread()
    code = ""
    try:
        error = response.json().get("error") or {}
        code = str(error.get("code") or error.get("type") or "")
    except (ValueError, AttributeError):
        pass
    return scrub(f"HTTP {response.status_code}" + (f" ({code})" if code else ""))


FAKE_HINT = (
    "Good question! Look at what the loop has to remember from one step to the next, and fill in the blanks "
    "one at a time. Press Run to try your code on the example. (This is the fake tutor used for tests.)"
)


class FakeProvider:
    """Deterministic canned replies, for tests. A question mentioning a solution, code or the answer gets the
    complete working code; any other question gets a short hint. A question containing FAKE_ERROR fails."""

    delay_s = 0.01  # between pieces, so that the reply really streams

    async def stream(self, messages: list[dict], solution_code: str | None = None):
        question = messages[-1]["content"].lower()
        if "fake_error" in question:
            raise LLMError("fake provider: simulated failure")
        if solution_code and any(word in question for word in ("solution", "code", "answer")):
            reply = f"Here is the complete working code:\n\n```python\n{solution_code.rstrip()}\n```\n\nIt passes the example."
        else:
            reply = FAKE_HINT
        words = reply.split(" ")
        for start in range(0, len(words), 3):
            await asyncio.sleep(self.delay_s)
            yield Chunk(text=" ".join(words[start:start + 3]) + (" " if start + 3 < len(words) else ""))
        tokens_in = sum(len(message["content"].split()) for message in messages)
        yield Chunk(tokens_in=tokens_in, tokens_out=len(reply.split()))


def get_provider():
    if config.LLM_PROVIDER == "fake":
        return FakeProvider()
    if config.LLM_PROVIDER == "openai_compatible":
        return OpenAICompatibleProvider()
    raise LLMError(f"unknown LLM_PROVIDER {config.LLM_PROVIDER!r} (use openai_compatible or fake)")


# --- helpers for the admin page ------------------------------------------------------------------------


def cost_usd(tokens_in: int | None, tokens_out: int | None) -> float:
    """Estimated cost of one exchange, from the configured prices per million tokens."""
    return ((tokens_in or 0) * config.LLM_PRICE_INPUT_PER_M + (tokens_out or 0) * config.LLM_PRICE_OUTPUT_PER_M) / 1e6


last_test: dict | None = None  # result of the last "Test LLM" (admin page)


async def test_connection() -> dict:
    """Send a tiny test prompt and time it: {"reachable", "latency_ms", "error", "tested_at_ms"}."""
    global last_test
    started = time.monotonic()
    error = None
    try:
        async for _ in get_provider().stream(TEST_PROMPT):
            pass
    except LLMError as exc:
        error = str(exc)
    last_test = {
        "reachable": error is None,
        "latency_ms": round((time.monotonic() - started) * 1000),
        "error": error,
        "tested_at_ms": round(time.time() * 1000),
    }
    return last_test


def status() -> dict:
    """What the admin LLM status box shows. Never the key itself."""
    return {
        "provider": config.LLM_PROVIDER,
        "model": config.LLM_MODEL if config.LLM_PROVIDER != "fake" else "fake (canned replies)",
        "base_url": config.LLM_BASE_URL if config.LLM_PROVIDER != "fake" else None,
        "key_set": has_api_key() if config.LLM_PROVIDER != "fake" else None,
        "max_messages": config.LLM_MAX_MESSAGES_PER_STUDENT,
        "last_test": last_test,
    }
