import os
import asyncio
import time
import logging
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import httpx

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://gateway:80")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [demo] %(message)s")
logger = logging.getLogger("demo-app")

app = FastAPI(title="AI Firewall Demo")

DEMO_POLICIES = [
    {
        "policy_id": "P-BLOCK-SSH",
        "conditions": [
            {"field": "destination_port", "operator": "==", "value": "22"},
            {"field": "source_ip", "operator": "!=", "value": "10.0.0.1"},
        ],
        "action": "block",
    },
    {
        "policy_id": "P-ALLOW-HTTPS",
        "conditions": [
            {"field": "destination_port", "operator": "==", "value": "443"},
            {"field": "protocol", "operator": "==", "value": "TCP"},
        ],
        "action": "allow",
    },
    {
        "policy_id": "P-ALLOW-HTTP",
        "conditions": [
            {"field": "destination_port", "operator": "==", "value": "80"},
            {"field": "protocol", "operator": "==", "value": "TCP"},
        ],
        "action": "allow",
    },
    {
        "policy_id": "P-ALERT-DNS-EXT",
        "conditions": [
            {"field": "destination_port", "operator": "==", "value": "53"},
            {"field": "protocol", "operator": "==", "value": "UDP"},
        ],
        "action": "alert",
    },
]

CONNECTION_SCENARIOS = [
    {"label": "HTTPS (internal)",    "source_ip": "192.168.1.{i}", "destination_ip": "10.0.0.5",  "destination_port": 443,   "protocol": "TCP"},
    {"label": "SSH (external)",      "source_ip": "203.0.113.{i}", "destination_ip": "10.0.0.5",  "destination_port": 22,    "protocol": "TCP"},
    {"label": "DNS over UDP",        "source_ip": "192.168.1.{i}", "destination_ip": "8.8.8.8",   "destination_port": 53,    "protocol": "UDP"},
    {"label": "Suspicious high-port","source_ip": "203.0.113.{i}", "destination_ip": "10.0.0.5",  "destination_port": 31337, "protocol": "TCP"},
    {"label": "HTTP (internal)",     "source_ip": "192.168.1.{i}", "destination_ip": "10.0.0.5",  "destination_port": 80,    "protocol": "TCP"},
    {"label": "Unknown UDP",         "source_ip": "198.51.100.{i}","destination_ip": "172.16.0.1", "destination_port": 9999,  "protocol": "UDP"},
    {"label": "FTP (external)",      "source_ip": "203.0.113.{i}", "destination_ip": "10.0.0.5",  "destination_port": 21,    "protocol": "TCP"},
    {"label": "SMTP relay",          "source_ip": "198.51.100.{i}","destination_ip": "10.0.0.5",  "destination_port": 25,    "protocol": "TCP"},
]


class DemoConfig(BaseModel):
    count: int = 20
    seed_policies: bool = True
    concurrency: int = 10


@app.post("/api/demo/run")
async def run_demo(config: DemoConfig):
    results = []

    async with httpx.AsyncClient(timeout=60.0, base_url=GATEWAY_URL) as client:
        if config.seed_policies:
            for policy in DEMO_POLICIES:
                try:
                    resp = await client.post("/policies", json=policy)
                    logger.info("Policy %s → %d", policy["policy_id"], resp.status_code)
                except Exception as e:
                    logger.warning("Policy seed error: %s", e)

        semaphore = asyncio.Semaphore(config.concurrency)

        async def send_one(i: int):
            scenario = CONNECTION_SCENARIOS[i % len(CONNECTION_SCENARIOS)]
            conn = {
                "source_ip": scenario["source_ip"].format(i=i % 256),
                "destination_ip": scenario["destination_ip"],
                "destination_port": scenario["destination_port"],
                "protocol": scenario["protocol"],
                "timestamp": "2025-04-30T12:34:56Z",
            }
            async with semaphore:
                start = time.time()
                resp = await client.post("/connections", json=conn)
                elapsed_ms = (time.time() - start) * 1000

            data = resp.json()
            return {
                **data,
                "request": conn,
                "scenario": scenario["label"],
                "response_time_ms": round(elapsed_ms, 1),
            }

        tasks = [send_one(i) for i in range(config.count)]
        raw = await asyncio.gather(*tasks, return_exceptions=True)

    ok = [r for r in raw if isinstance(r, dict)]
    errors = [str(r) for r in raw if not isinstance(r, dict)]

    decisions = {}
    scores = []
    times = []
    for r in ok:
        d = r.get("decision", "unknown")
        decisions[d] = decisions.get(d, 0) + 1
        if r.get("anomaly_score") is not None:
            scores.append(r["anomaly_score"])
        times.append(r.get("response_time_ms", 0))

    return {
        "total": len(ok),
        "errors": len(errors),
        "decisions": decisions,
        "avg_score": round(sum(scores) / len(scores), 4) if scores else None,
        "avg_response_ms": round(sum(times) / len(times), 1) if times else 0,
        "p95_response_ms": round(sorted(times)[int(len(times) * 0.95)] if times else 0, 1),
        "results": ok,
    }


@app.post("/api/demo/seed")
async def seed_policies():
    created = []
    async with httpx.AsyncClient(timeout=10.0, base_url=GATEWAY_URL) as client:
        for policy in DEMO_POLICIES:
            resp = await client.post("/policies", json=policy)
            created.append({"policy_id": policy["policy_id"], "status": resp.status_code})
    return {"policies": created}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy(path: str, request: Request):
    body = await request.body()
    ct = request.headers.get("content-type", "application/json")

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.request(
            method=request.method,
            url=f"{GATEWAY_URL}/{path}",
            content=body,
            headers={"content-type": ct},
        )
    return Response(
        content=resp.content,
        status_code=resp.status_code,
        headers={"content-type": resp.headers.get("content-type", "application/json")},
    )


app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
