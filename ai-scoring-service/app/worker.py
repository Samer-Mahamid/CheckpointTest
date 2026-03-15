import asyncio
import json
import logging
import time

import redis.asyncio as aioredis

from .scorer import compute_anomaly_score
from .rate_limiter import TokenBucket
from . import config

logger = logging.getLogger("ai-worker")


class ScoringWorker:
    """
    Pulls scoring requests from Redis queue, rate-limits to configured
    requests/sec per instance, computes scores, and writes results back.
    """

    def __init__(self, redis_url: str, rate_limit: int):
        self.redis_url = redis_url
        self.rate_limit = rate_limit
        self.bucket = TokenBucket(rate=rate_limit)
        self.processed_count = 0
        self.total_latency_ms = 0.0

    async def run(self) -> None:
        r = aioredis.from_url(self.redis_url, decode_responses=True)
        logger.info(
            "AI Scoring Worker started — rate limit: %d req/sec", self.rate_limit
        )

        try:
            while True:
                item = await r.brpop(config.AI_QUEUE_KEY, timeout=1)
                if item is None:
                    continue

                _, payload = item
                request = json.loads(payload)
                request_id = request["request_id"]
                conn_data = request["connection_data"]
                enqueued_at = request.get("enqueued_at", time.time())

                await self.bucket.acquire()

                score = compute_anomaly_score(conn_data)
                result = json.dumps({"anomaly_score": score})
                await r.set(
                    f"{config.AI_RESULT_PREFIX}{request_id}",
                    result,
                    ex=config.AI_RESULT_TTL_SECONDS,
                )

                latency_ms = (time.time() - enqueued_at) * 1000
                self.processed_count += 1
                self.total_latency_ms += latency_ms

                if self.processed_count % 500 == 0:
                    avg = self.total_latency_ms / self.processed_count
                    logger.info(
                        "Processed %d requests — avg queue latency: %.1fms",
                        self.processed_count,
                        avg,
                    )
        except asyncio.CancelledError:
            logger.info("Worker shutting down. Processed %d total.", self.processed_count)
        finally:
            await r.close()
