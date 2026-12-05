"""Retry with exponential backoff + jitter for flaky upstream APIs (OpenRouter, Tavily).

Retries on network errors / timeouts (``httpx.TransportError``) and on HTTP 408,
429 and 5xx, honouring ``Retry-After`` (capped). Configured from Settings:
RETRY_ATTEMPTS, RETRY_BACKOFF_S, RETRY_MAX_WAIT_S.
"""

from __future__ import annotations

import asyncio
import email.utils
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from app.config import Settings

log = logging.getLogger(__name__)

# Indirection so tests can patch the wait without touching asyncio globally.
sleep = asyncio.sleep


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3  # total tries per request (1 = no retry)
    backoff_s: float = 1.0  # first wait; doubles on each retry (1s, 2s, 4s, ...)
    max_wait_s: float = 10.0  # cap for both backoff and Retry-After

    @classmethod
    def from_settings(cls, s: Settings) -> RetryPolicy:
        return cls(
            attempts=max(1, s.retry_attempts),
            backoff_s=max(0.0, s.retry_backoff_s),
            max_wait_s=max(0.0, s.retry_max_wait_s),
        )

    def delay(self, retry_index: int, retry_after: float | None = None) -> float:
        """Seconds to wait before retry number ``retry_index`` (0-based)."""
        if retry_after is not None:
            return min(max(retry_after, 0.0), self.max_wait_s)
        base = self.backoff_s * (2**retry_index)
        return min(base + random.uniform(0, base / 2), self.max_wait_s)


NO_RETRY = RetryPolicy(attempts=1)


def is_retryable_status(status: int) -> bool:
    return status in (408, 429) or status >= 500


def is_quota_exhausted(response: httpx.Response) -> bool:
    """A daily quota 429 (e.g. OpenRouter "free-models-per-day"): retrying only wastes time."""
    if response.status_code != 429:
        return False
    try:
        body = response.text.lower()
    except Exception:  # streaming/undecodable body
        return False
    return "per-day" in body or "per day" in body or "daily" in body


def parse_retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())


async def request_with_retry(
    send: Callable[[], Awaitable[httpx.Response]],
    policy: RetryPolicy,
    what: str,
) -> httpx.Response:
    """Call ``send()`` until it returns a non-retryable response or attempts run out.

    Returns the last response (which may still have a retryable status), or raises
    the last ``httpx.TransportError`` if every attempt failed at network level.
    """
    attempts = max(1, policy.attempts)
    for i in range(attempts):
        last = i == attempts - 1
        try:
            response = await send()
        except httpx.TransportError as e:
            if last:
                raise
            wait = policy.delay(i)
            log.warning("%s: %s, retry %d/%d in %.1fs", what, type(e).__name__, i + 1,
                        attempts - 1, wait)
        else:
            if not is_retryable_status(response.status_code) or last or is_quota_exhausted(response):
                return response
            wait = policy.delay(i, parse_retry_after(response))
            log.warning("%s: HTTP %d, retry %d/%d in %.1fs", what, response.status_code, i + 1,
                        attempts - 1, wait)
        await sleep(wait)
    raise AssertionError("unreachable")  # pragma: no cover
