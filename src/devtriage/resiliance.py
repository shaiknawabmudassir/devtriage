"""Async timeout and retry helpers with exponential backoff and jitter."""

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx

from devtriage.config import RetryPolicy

T = TypeVar("T")

RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


class RetryableHTTPError(Exception):
    """Raised for transient HTTP status codes eligible for retry."""

    def __init__(self, status_code: int, message: str = "") -> None:
        self.status_code = status_code
        super().__init__(message or f"Retryable HTTP status: {status_code}")


def _is_retryable(exc: BaseException) -> bool:
    """Return True only for transient timeouts, connection resets, or retryable HTTP codes."""
    if isinstance(exc, (asyncio.TimeoutError, httpx.TimeoutException, httpx.ConnectError, RetryableHTTPError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_STATUS_CODES
    return False


async def call_with_retry(
    operation: Callable[[], Awaitable[T]],
    policy: RetryPolicy,
) -> T:
    """Execute an async operation with per-attempt timeout and bounded backoff + jitter."""
    last_exc: BaseException | None = None

    for attempt in range(1, policy.max_attempts + 1):
        try:
            return await asyncio.wait_for(operation(), timeout=policy.attempt_timeout_sec)
        except BaseException as exc:  # noqa: BLE001 - intentional boundary check
            last_exc = exc
            if attempt >= policy.max_attempts or not _is_retryable(exc):
                raise

            exp_delay = min(policy.max_delay_sec, policy.base_delay_sec * (2 ** (attempt - 1)))
            jitter = random.uniform(0.0, exp_delay * 0.25)  # noqa: S311
            await asyncio.sleep(exp_delay + jitter)

    assert last_exc is not None
    raise last_exc