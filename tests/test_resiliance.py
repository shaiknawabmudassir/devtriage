"""Unit tests for retry/backoff behavior."""

import asyncio
import pytest

from devtriage.config import RetryPolicy
from devtriage.resiliance import call_with_retry


@pytest.mark.asyncio
async def test_retries_then_succeeds() -> None:
    calls = 0

    async def flaky_op() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise asyncio.TimeoutError("transient timeout")
        return "ok"

    policy = RetryPolicy(max_attempts=3, base_delay_sec=0.01, max_delay_sec=0.05, attempt_timeout_sec=1.0)
    result = await call_with_retry(flaky_op, policy)
    assert result == "ok"
    assert calls == 3


@pytest.mark.asyncio
async def test_does_not_retry_value_error() -> None:
    calls = 0

    async def bad_op() -> str:
        nonlocal calls
        calls += 1
        raise ValueError("bad input")

    policy = RetryPolicy(max_attempts=3, base_delay_sec=0.01, max_delay_sec=0.05, attempt_timeout_sec=1.0)
    with pytest.raises(ValueError, match="bad input"):
        await call_with_retry(bad_op, policy)
    assert calls == 1