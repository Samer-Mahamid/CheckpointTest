"""
Decision pipeline — orchestrates policy evaluation, AI scoring, and
final action determination for each incoming connection.
"""

import asyncio
import json
import logging
import time
import uuid

import redis.asyncio as aioredis

from . import config
from .models import ConnectionRequest, ConnectionResponse
from .policy_evaluator import get_all_policies, find_matching_policy

logger = logging.getLogger("connection-service.decision")


def action_from_score(score: float, has_alert_policy: bool) -> str:
    if score > config.SCORE_BLOCK_THRESHOLD:
        return "block"
    if score >= config.SCORE_ALERT_THRESHOLD:
        return "alert"
    if has_alert_policy:
        return "alert"
    return "allow"


async def request_ai_score(
    r: aioredis.Redis, request_id: str, conn_data: dict
) -> float | None:
    """Enqueue a scoring request and poll for the result."""
    queue_depth = await r.llen(config.AI_QUEUE_KEY)
    if queue_depth > config.DEGRADATION_QUEUE_THRESHOLD:
        logger.warning(
            "AI queue depth %d exceeds threshold — using degradation score",
            queue_depth,
        )
        return config.GRACEFUL_DEGRADATION_SCORE

    payload = json.dumps(
        {
            "request_id": request_id,
            "connection_data": conn_data,
            "enqueued_at": time.time(),
        }
    )
    await r.lpush(config.AI_QUEUE_KEY, payload)

    result_key = f"{config.AI_RESULT_PREFIX}{request_id}"
    deadline = time.time() + config.AI_RESULT_TIMEOUT
    interval = config.AI_RESULT_POLL_INTERVAL_START

    while time.time() < deadline:
        result = await r.get(result_key)
        if result is not None:
            await r.delete(result_key)
            return json.loads(result)["anomaly_score"]
        await asyncio.sleep(interval)
        interval = min(interval * 1.5, config.AI_RESULT_POLL_INTERVAL_MAX)

    logger.error("AI score timeout for request %s", request_id)
    return None


async def store_connection(
    r: aioredis.Redis, connection_id: str, conn_data: dict, result: dict
) -> None:
    record = {**result, "connection_data": conn_data}
    await r.set(
        f"{config.CONNECTION_KEY_PREFIX}{connection_id}",
        json.dumps(record),
        ex=config.CONNECTION_TTL_SECONDS,
    )


async def evaluate_connection(
    r: aioredis.Redis, request: ConnectionRequest
) -> ConnectionResponse:
    connection_id = str(uuid.uuid4())

    conn_data = {
        "source_ip": request.source_ip,
        "destination_ip": request.destination_ip,
        "destination_port": request.destination_port,
        "protocol": request.protocol,
        "timestamp": request.timestamp.isoformat(),
    }

    policies = await get_all_policies(r)
    matched = find_matching_policy(policies, conn_data)

    result = {
        "connection_id": connection_id,
        "decision": None,
        "anomaly_score": None,
        "matched_policy": matched["policy_id"] if matched else None,
    }

    if matched and matched["action"] in ("allow", "block"):
        result["decision"] = matched["action"]
        await store_connection(r, connection_id, conn_data, result)
        logger.info(
            "Connection %s → %s (policy %s)",
            connection_id, result["decision"], matched["policy_id"],
        )
        return ConnectionResponse(**result)

    has_alert_policy = matched is not None and matched["action"] == "alert"

    score = await request_ai_score(r, connection_id, conn_data)

    if score is not None:
        result["anomaly_score"] = score
        result["decision"] = action_from_score(score, has_alert_policy)
    else:
        result["anomaly_score"] = config.GRACEFUL_DEGRADATION_SCORE
        result["decision"] = "alert"

    await store_connection(r, connection_id, conn_data, result)
    logger.info(
        "Connection %s → %s (score=%.4f, policy=%s)",
        connection_id,
        result["decision"],
        result["anomaly_score"],
        result.get("matched_policy"),
    )
    return ConnectionResponse(**result)
