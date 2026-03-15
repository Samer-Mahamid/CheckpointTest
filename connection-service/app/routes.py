import json
import logging

from fastapi import APIRouter, HTTPException

from .models import ConnectionRequest, ConnectionResponse
from .decision import evaluate_connection
from .redis_client import get_redis
from . import config

logger = logging.getLogger("connection-service")
router = APIRouter()


@router.post("/connections", response_model=ConnectionResponse)
async def submit_connection(request: ConnectionRequest):
    r = await get_redis()
    return await evaluate_connection(r, request)


@router.get("/connections/{connection_id}")
async def get_connection(connection_id: str):
    r = await get_redis()
    data = await r.get(f"{config.CONNECTION_KEY_PREFIX}{connection_id}")
    if not data:
        raise HTTPException(status_code=404, detail="Connection not found")
    return json.loads(data)
