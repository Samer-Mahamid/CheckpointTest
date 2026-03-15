"""
Local policy evaluation — runs inside the Connection Service to avoid
a network hop per request. Policies are read from the Redis cache that
the Policy Service writes through on create/update.
"""

import json
import logging
from typing import Optional

import redis.asyncio as aioredis

from . import config

logger = logging.getLogger("connection-service.policy")


def evaluate_condition(condition: dict, conn_data: dict) -> bool:
    field = condition["field"]
    operator = condition["operator"]
    target = condition["value"]

    actual = conn_data.get(field)
    if actual is None:
        return False

    actual_str = str(actual)
    target_str = str(target)

    if operator == "==":
        return actual_str == target_str
    if operator == "!=":
        return actual_str != target_str
    if operator == "in":
        return actual_str in [v.strip() for v in target_str.split(",")]
    if operator == "not_in":
        return actual_str not in [v.strip() for v in target_str.split(",")]

    try:
        actual_num = float(actual_str)
        target_num = float(target_str)
    except (ValueError, TypeError):
        return False

    if operator == ">":
        return actual_num > target_num
    if operator == "<":
        return actual_num < target_num
    if operator == ">=":
        return actual_num >= target_num
    if operator == "<=":
        return actual_num <= target_num

    return False


def evaluate_policy(policy: dict, conn_data: dict) -> bool:
    return all(evaluate_condition(c, conn_data) for c in policy.get("conditions", []))


async def get_all_policies(r: aioredis.Redis) -> list[dict]:
    policy_ids = await r.smembers(config.POLICY_INDEX_KEY)
    if not policy_ids:
        return []

    pipe = r.pipeline()
    for pid in policy_ids:
        pipe.get(f"{config.POLICY_KEY_PREFIX}{pid}")
    results = await pipe.execute()

    return [json.loads(data) for data in results if data is not None]


def find_matching_policy(policies: list[dict], conn_data: dict) -> Optional[dict]:
    """First-match wins: returns the first policy whose conditions all match."""
    for policy in policies:
        if evaluate_policy(policy, conn_data):
            return policy
    return None
