"""Minimal OpenRouter chat client (OpenAI-compatible API) with retries and model fallback."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from app.services.retry import NO_RETRY, RetryPolicy, request_with_retry

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 90.0
# Free reasoning models (e.g. nemotron) spend output tokens on hidden thinking before
# the answer: callers' max_tokens is the budget for the *answer*, this is added on top.
REASONING_HEADROOM_TOKENS = 4000
# Models that refuse reasoning.enabled=false (e.g. Gemini): learned at runtime, they get
# the lowest reasoning effort instead.
_MANDATORY_REASONING: set[str] = set()


_SEMAPHORES: dict[int, asyncio.Semaphore] = {}


def _concurrency_slot(limit: int) -> asyncio.Semaphore:
    if limit not in _SEMAPHORES:
        _SEMAPHORES[limit] = asyncio.Semaphore(limit)
    return _SEMAPHORES[limit]


def _reasoning_param(model: str) -> dict[str, Any]:
    if model in _MANDATORY_REASONING:
        return {"effort": "low"}
    return {"enabled": False}  # no hidden thinking: faster, never truncates the answer


class LLMUnavailable(RuntimeError):
    """No API key configured, or every model in the fallback list failed."""


class LLMClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        api_key: str | None,
        models: list[str],
        base_url: str = "https://openrouter.ai/api/v1",
        *,
        timeout: float = DEFAULT_TIMEOUT_S,
        retry: RetryPolicy | None = None,
        max_concurrency: int = 2,
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._models = models
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._retry = retry or NO_RETRY
        self._max_concurrency = max(1, max_concurrency)

    @property
    def available(self) -> bool:
        return bool(self._api_key and self._models)

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1200,
        timeout: float | None = None,
        json_mode: bool = False,
    ) -> str:
        """Return the assistant text.

        Each model is retried with exponential backoff on 429/5xx/network errors/
        timeouts (see RetryPolicy), then the next model in the list is tried.
        ``timeout`` is per HTTP call (default LLM_TIMEOUT_S).
        """
        if not self.available:
            raise LLMUnavailable("OPENROUTER_API_KEY not set")
        timeout = self._timeout if timeout is None else timeout
        last_err: Exception | None = None
        for model in self._models:
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens + REASONING_HEADROOM_TOKENS,
                "reasoning": _reasoning_param(model),
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            try:
                r = await self._post(model, payload, timeout)
                if r.status_code == 400 and "reasoning is mandatory" in r.text.lower():
                    _MANDATORY_REASONING.add(model)
                    payload["reasoning"] = _reasoning_param(model)
                    r = await self._post(model, payload, timeout)
                if r.status_code == 400:  # model may reject response_format / reasoning
                    payload.pop("response_format", None)
                    payload.pop("reasoning", None)
                    r = await self._post(model, payload, timeout)
            except httpx.HTTPError as e:
                last_err = e
                log.warning("LLM %s failed: %s, trying next model", model, e)
                continue
            if r.status_code >= 400:
                last_err = RuntimeError(f"{model}: HTTP {r.status_code}")
                log.warning("LLM %s returned HTTP %s, trying next model", model, r.status_code)
                continue
            try:
                body = r.json()
                if "error" in body:
                    last_err = RuntimeError(f"{model}: {body['error']}")
                    log.warning("LLM %s returned an error: %s", model, body["error"])
                    continue
                choice = body["choices"][0]
                content = choice["message"].get("content") or ""
                if not content.strip():
                    last_err = RuntimeError(
                        f"{model}: empty content (finish_reason={choice.get('finish_reason')})")
                    log.warning("LLM %s returned empty content (finish_reason=%s), trying next "
                                "model", model, choice.get("finish_reason"))
                    continue
                return content
            except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
                last_err = e
                log.warning("LLM %s returned an unexpected body: %s", model, e)
        raise LLMUnavailable(f"all models failed: {last_err}")

    async def _post(self, model: str, payload: dict[str, Any], timeout: float) -> httpx.Response:
        async def send() -> httpx.Response:
            # Process-wide limit so one scan's parallel AI checks don't trip provider
            # per-minute rate limits. Held per attempt, not during retry backoff.
            async with _concurrency_slot(self._max_concurrency):
                return await self._http.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "X-Title": "KYM - Know Your Merchant",
                    },
                    json=payload,
                    timeout=timeout,
                )

        return await request_with_retry(send, self._retry, f"LLM {model}")

    async def complete_json(
        self, system: str, user: str, **kw: Any
    ) -> dict[str, Any]:
        """Ask for a JSON object and parse it leniently (free models often wrap it)."""
        text = await self.complete(
            [
                {"role": "system", "content": system + "\nRespond with a single JSON object only."},
                {"role": "user", "content": user},
            ],
            json_mode=True,
            **kw,
        )
        return parse_json_object(text)


def parse_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in LLM output")
    return json.loads(text[start : end + 1])
