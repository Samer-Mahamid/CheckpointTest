import asyncio
import logging
import signal

from .worker import ScoringWorker
from . import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("ai-scoring-service")


async def main() -> None:
    worker = ScoringWorker(
        redis_url=config.REDIS_URL,
        rate_limit=config.RATE_LIMIT_PER_SECOND,
    )

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    worker_task = asyncio.create_task(worker.run())

    await stop_event.wait()
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass
    logger.info("AI Scoring Service shut down cleanly")


if __name__ == "__main__":
    asyncio.run(main())
