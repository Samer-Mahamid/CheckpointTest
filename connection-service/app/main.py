import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from .routes import router
from .redis_client import get_redis, close_redis
from . import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.getLogger("connection-service").info("Connection Service starting")
    yield
    await close_redis()
    logging.getLogger("connection-service").info("Connection Service stopped")


app = FastAPI(title="Connection Service", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
async def health():
    r = await get_redis()
    queue_depth = await r.llen(config.AI_QUEUE_KEY)
    return {
        "status": "healthy",
        "service": "connection-service",
        "ai_queue_depth": queue_depth,
    }
