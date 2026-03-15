import asyncio
import time


class TokenBucket:
    """
    Async token bucket rate limiter.
    Allows up to `rate` operations per second with burst capacity of `capacity`.
    acquire() blocks until a token is available — never rejects.
    """

    def __init__(self, rate: float, capacity: float | None = None):
        self.rate = rate
        self.capacity = capacity if capacity is not None else rate
        self.tokens = self.capacity
        self._last_refill = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self._last_refill = now

    async def acquire(self) -> None:
        """Block until a token is available."""
        while True:
            self._refill()
            if self.tokens >= 1.0:
                self.tokens -= 1.0
                return
            wait_time = (1.0 - self.tokens) / self.rate
            await asyncio.sleep(wait_time)

    def try_acquire(self) -> bool:
        """Non-blocking: returns True if a token was available, False otherwise."""
        self._refill()
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False
