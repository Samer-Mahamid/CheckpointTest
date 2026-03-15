import os


REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
SERVICE_PORT = int(os.getenv("SERVICE_PORT", "8001"))

POLICY_KEY_PREFIX = "policy:"
POLICY_INDEX_KEY = "policies:index"
