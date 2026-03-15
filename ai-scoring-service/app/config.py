import os


REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
RATE_LIMIT_PER_SECOND = int(os.getenv("RATE_LIMIT_PER_SECOND", "100"))

AI_QUEUE_KEY = "ai:queue"
AI_RESULT_PREFIX = "ai:result:"
AI_RESULT_TTL_SECONDS = 60
