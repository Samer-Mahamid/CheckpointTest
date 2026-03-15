import json
import logging

from fastapi import APIRouter, HTTPException
from .models import PolicyCreate, PolicyUpdate
from .redis_client import get_redis
from . import config

logger = logging.getLogger("policy-service")
router = APIRouter()


@router.post("/policies", status_code=201)
async def create_policy(policy: PolicyCreate):
    r = await get_redis()

    exists = await r.exists(f"{config.POLICY_KEY_PREFIX}{policy.policy_id}")
    if exists:
        raise HTTPException(status_code=409, detail="Policy already exists")

    policy_data = policy.model_dump()
    await r.set(
        f"{config.POLICY_KEY_PREFIX}{policy.policy_id}",
        json.dumps(policy_data),
    )
    await r.sadd(config.POLICY_INDEX_KEY, policy.policy_id)

    logger.info("Policy created: %s action=%s", policy.policy_id, policy.action)
    return policy_data


@router.put("/policies/{policy_id}", status_code=200)
async def update_policy(policy_id: str, update: PolicyUpdate):
    r = await get_redis()

    existing = await r.get(f"{config.POLICY_KEY_PREFIX}{policy_id}")
    if not existing:
        raise HTTPException(status_code=404, detail="Policy not found")

    policy_data = {
        "policy_id": policy_id,
        "conditions": [c.model_dump() for c in update.conditions],
        "action": update.action,
    }
    await r.set(f"{config.POLICY_KEY_PREFIX}{policy_id}", json.dumps(policy_data))

    logger.info("Policy updated: %s action=%s", policy_id, update.action)
    return policy_data


@router.get("/policies/{policy_id}")
async def get_policy(policy_id: str):
    r = await get_redis()
    data = await r.get(f"{config.POLICY_KEY_PREFIX}{policy_id}")
    if not data:
        raise HTTPException(status_code=404, detail="Policy not found")
    return json.loads(data)


@router.get("/policies")
async def list_policies():
    r = await get_redis()
    policy_ids = await r.smembers(config.POLICY_INDEX_KEY)
    policies = []
    for pid in policy_ids:
        data = await r.get(f"{config.POLICY_KEY_PREFIX}{pid}")
        if data:
            policies.append(json.loads(data))
    return policies
