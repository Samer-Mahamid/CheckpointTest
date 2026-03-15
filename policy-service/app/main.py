import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from .routes import router
from .redis_client import close_redis

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.getLogger("policy-service").info("Policy Service starting")
    yield
    await close_redis()
    logging.getLogger("policy-service").info("Policy Service stopped")


app = FastAPI(title="Policy Service", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "policy-service"}
