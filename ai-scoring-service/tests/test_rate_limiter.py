"""Unit tests for the token bucket rate limiter."""

import asyncio
import time
import pytest
from app.rate_limiter import TokenBucket


class TestTokenBucket:
    def test_try_acquire_within_capacity(self):
        bucket = TokenBucket(rate=10, capacity=10)
        for _ in range(10):
            assert bucket.try_acquire() is True
        assert bucket.try_acquire() is False

    def test_tokens_refill_over_time(self):
        bucket = TokenBucket(rate=100, capacity=100)
        for _ in range(100):
            bucket.try_acquire()
        assert bucket.try_acquire() is False
        time.sleep(0.05)
        assert bucket.try_acquire() is True

    @pytest.mark.asyncio
    async def test_acquire_blocks_and_completes(self):
        bucket = TokenBucket(rate=100, capacity=1)
        bucket.try_acquire()
        start = time.monotonic()
        await bucket.acquire()
        elapsed = time.monotonic() - start
        assert elapsed >= 0.005, "Should have waited for token refill"

    @pytest.mark.asyncio
    async def test_rate_limiting_accuracy(self):
        """Acquire 20 tokens at rate=100/sec, should take ~0.2 seconds."""
        bucket = TokenBucket(rate=100, capacity=1)
        start = time.monotonic()
        for _ in range(20):
            await bucket.acquire()
        elapsed = time.monotonic() - start
        assert 0.15 < elapsed < 0.4, f"Expected ~0.2s, got {elapsed:.3f}s"
