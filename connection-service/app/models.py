from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class ConnectionRequest(BaseModel):
    source_ip: str
    destination_ip: str
    destination_port: int
    protocol: str
    timestamp: datetime


class ConnectionResponse(BaseModel):
    connection_id: str
    decision: str
    anomaly_score: Optional[float] = None
    matched_policy: Optional[str] = None
