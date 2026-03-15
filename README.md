# AI-Driven Firewall — Backend Prototype

A microservices-based backend that analyzes network connections, applies defined security policies, integrates AI-based anomaly detection, and determines real-time security actions (allow, alert, block).

## Project Structure

```
├── docker-compose.yml                 # Orchestrates all services
├── gateway/
│   └── nginx.conf                     # API gateway routing config
├── connection-service/                # Decision orchestrator (port 8000)
│   ├── app/
│   │   ├── main.py                    # FastAPI app + health endpoint
│   │   ├── routes.py                  # POST /connections, GET /connections/{id}
│   │   ├── decision.py                # Decision pipeline: policy → AI queue → action
│   │   ├── policy_evaluator.py        # Local policy evaluation (8 operators)
│   │   ├── models.py                  # Pydantic request/response schemas
│   │   ├── config.py                  # Thresholds, keys, timeouts
│   │   └── redis_client.py            # Async Redis connection
│   ├── tests/                         # 37 tests
│   ├── Dockerfile
│   └── requirements.txt
├── policy-service/                    # Policy CRUD service (port 8001)
│   ├── app/
│   │   ├── main.py                    # FastAPI app + health endpoint
│   │   ├── routes.py                  # POST/PUT/GET /policies
│   │   ├── models.py                  # Validation: fields, operators, actions
│   │   ├── config.py
│   │   └── redis_client.py
│   ├── tests/                         # 10 tests
│   ├── Dockerfile
│   └── requirements.txt
├── ai-scoring-service/                # AI queue workers (3 replicas)
│   ├── app/
│   │   ├── main.py                    # Worker entry point with signal handling
│   │   ├── worker.py                  # BRPOP loop: queue → rate-limit → score → result
│   │   ├── scorer.py                  # Mock AI scoring (feature-based)
│   │   ├── rate_limiter.py            # Token bucket (100 req/sec per instance)
│   │   └── config.py
│   ├── tests/                         # 10 tests
│   ├── Dockerfile
│   └── requirements.txt
├── demo-app/                          # Web dashboard for E2E demo (port 3000)
│   ├── app/
│   │   ├── main.py                    # Proxy + demo runner backend
│   │   └── static/index.html          # Single-page dashboard
│   ├── Dockerfile
│   └── requirements.txt
├── tests/
│   └── test_load.py                   # Burst + sustained traffic load test
└── README.md
```

## Architecture

```
     Clients (up to 1000 req/sec)
              │
              ▼
     ┌─────────────────┐
     │ Nginx Gateway:80│  ← single public entry point
     └────────┬────────┘
              │  routes by path
    ┌─────────┼──────────────┐
    │ /policies         /connections
    ▼                        ▼
┌────────────┐       ┌────────────────┐
│  Policy    │       │  Connection    │
│  Service   │       │  Service       │
│  :8001     │       │  :8000         │
└─────┬──────┘       └──┬──────┬──────┘
      │ write-through    │      │ push to queue
      ▼                  ▼      ▼
   ┌─────────────────────────────────┐
   │            Redis                │
   │  policies:*  │  ai:queue  │ connection:*  │
   └──────────────┼────────────┼───────────────┘
                  │ competing consumers
         ┌────────┼────────┐
         ▼        ▼        ▼
     ┌──────┐┌──────┐┌──────┐
     │AI #1 ││AI #2 ││AI #3 │  ← each 100 req/sec
     │Worker││Worker││Worker│  ← BRPOP → score → SET result
     └──────┘└──────┘└──────┘
```

### Services

| Service | Port | Role | Scales by |
|---------|------|------|-----------|
| **Nginx Gateway** | 80 (public) | Single entry point, path-based routing | Load balancer config |
| **Connection Service** | 8000 (internal) | Decision orchestration, policy evaluation | Horizontal (stateless) |
| **Policy Service** | 8001 (internal) | Policy CRUD with Redis write-through cache | 1–2 instances sufficient |
| **AI Scoring Service** | — (worker) | Queue consumer, rate-limited at 100 req/sec/instance | Replicas (N × 100 req/sec) |
| **Redis** | 6379 (internal) | Policy cache, AI work queue, connection storage | Redis Cluster |
| **Demo App** | 3000 (public) | Web dashboard for testing and demo | Not scaled |

### Decision Flow

```
POST /connections arrives
    │
    ├─► Read policies from Redis cache (no network hop to Policy Service)
    │   Evaluate all policies against connection fields
    │       │
    │       ├─ match(allow) → return ALLOW immediately
    │       ├─ match(block) → return BLOCK immediately
    │       ├─ match(alert) → enqueue for AI score → refine decision
    │       └─ no match     → enqueue for AI score → decide from scratch
    │
    └─► AI Score thresholds:
            score > 0.8  → BLOCK
            0.5 ≤ score ≤ 0.8 → ALERT
            score < 0.5  → ALLOW (or confirm ALERT if policy said alert)
```

### Scalability Design

| Challenge | Solution |
|-----------|----------|
| 1000 req/sec peaks | Async FastAPI handles thousands of concurrent connections per instance |
| AI limit 100 req/sec per instance | Redis queue decouples traffic from AI; scale AI replicas for more throughput |
| Burst absorption | Redis List queue buffers requests while AI workers drain at their rate |
| Policy evaluation at scale | Policies cached in Redis, evaluated locally — zero network hops |
| Graceful degradation | If queue depth > 2000, assign conservative score 0.65 (→ alert) instead of waiting |
| Horizontal scaling | Connection Service is stateless (all state in Redis) — add instances behind LB |

## How to Run

### Prerequisites

- Docker and Docker Compose

### Start Everything

```bash
docker-compose up --build
```

This starts **8 containers**:

| Container | Description |
|-----------|-------------|
| `redis` | Shared state store |
| `policy-service` | Policy CRUD API |
| `connection-service` | Connection evaluation API |
| `ai-scoring-service` ×3 | AI scoring workers (300 req/sec total) |
| `gateway` | Nginx API gateway on **port 80** |
| `demo-app` | Web dashboard on **port 3000** |

### Open the Demo Dashboard

Navigate to **http://localhost:3000** in your browser.

The dashboard provides:
- **Metrics panel** — live counters for allow/alert/block decisions, avg AI score, avg latency
- **Policy management** — view all policies, add new ones
- **Connection submission** — manual form to test individual connections
- **Demo buttons** — "Demo 10", "Demo 50", "Load 200" fire batches of realistic mixed traffic
- **Connection log** — color-coded live feed showing every decision, policy match, AI score, and response time

### Use the API Directly

All API requests go through the Nginx gateway on **port 80**:

```
http://localhost/connections  →  Connection Service
http://localhost/policies     →  Policy Service
http://localhost/health/*     →  Health checks
```

### Run Unit Tests (no Docker needed)

Each microservice has its own isolated test suite:

```bash
pip install fastapi pydantic redis pytest pytest-asyncio fakeredis httpx uvicorn

# Connection Service — 37 tests (policy engine, decision logic, API)
cd connection-service && python -m pytest tests/ -v && cd ..

# AI Scoring Service — 10 tests (scorer accuracy, rate limiter)
cd ai-scoring-service && python -m pytest tests/ -v && cd ..

# Policy Service — 10 tests (CRUD, validation, edge cases)
cd policy-service && python -m pytest tests/ -v && cd ..
```

### Run Load Tests (requires running services)

```bash
pip install aiohttp

docker-compose up -d --build
python tests/test_load.py
```

## Example API Requests (curl)

### Create a Policy

```bash
curl -X POST http://localhost/policies \
  -H "Content-Type: application/json" \
  -d '{
    "policy_id": "P-001",
    "conditions": [
      {"field": "destination_port", "operator": "==", "value": "22"},
      {"field": "source_ip", "operator": "!=", "value": "10.0.0.1"}
    ],
    "action": "block"
  }'
```

### Update a Policy

```bash
curl -X PUT http://localhost/policies/P-001 \
  -H "Content-Type: application/json" \
  -d '{
    "conditions": [
      {"field": "destination_port", "operator": "!=", "value": "443"},
      {"field": "source_ip", "operator": "==", "value": "192.168.1.10"}
    ],
    "action": "block"
  }'
```

### List All Policies

```bash
curl http://localhost/policies
```

### Submit a Connection

```bash
curl -X POST http://localhost/connections \
  -H "Content-Type: application/json" \
  -d '{
    "source_ip": "192.168.1.10",
    "destination_ip": "10.0.0.5",
    "destination_port": 443,
    "protocol": "TCP",
    "timestamp": "2025-04-30T12:34:56Z"
  }'
```

Response:

```json
{
  "connection_id": "550e8400-e29b-41d4-a716-446655440000",
  "decision": "allow",
  "anomaly_score": null,
  "matched_policy": "P-002"
}
```

### Retrieve a Connection Decision

```bash
curl http://localhost/connections/{connection_id}
```

### Health Checks

```bash
curl http://localhost/health              # Gateway
curl http://localhost/health/connection   # Connection Service (includes queue depth)
curl http://localhost/health/policy       # Policy Service
```

## AI Anomaly Scoring Approach

The AI scorer is **mocked** with a deterministic feature-based function that simulates realistic ML model behavior. It is designed to be **swapped** for a real model by replacing `compute_anomaly_score()` in `ai-scoring-service/app/scorer.py`.

### Scoring Features

| Feature | Effect on Score |
|---------|----------------|
| Well-known destination port (80, 443, 22...) | Lowers score (-suspicious) |
| High/unusual port (>10000) | Raises score (+suspicious) |
| Internal source IP (10.x, 192.168.x) | Lowers score |
| External source IP | Raises score |
| UDP protocol | Slightly raises score |
| Unknown/invalid protocol | Significantly raises score |
| SHA-256 hash of connection tuple | Deterministic variance per unique connection |
| Random jitter (±0.03) | Simulates model inference non-determinism |

### Rate Limiting

Each AI worker instance enforces a **token bucket** at 100 req/sec. The bucket blocks (never drops) — if tokens are exhausted, the worker waits until the next token refills. This guarantees:
- Exactly 100 req/sec per instance maximum
- All requests are eventually processed (no 429 errors in the queue-based design)
- Scale by adding replicas: 3 workers = 300 req/sec capacity

### Queue-Based Integration

Instead of calling the AI service via HTTP (which would require retry logic for 429 errors), the Connection Service pushes scoring requests to a Redis List. AI workers pull from this queue using `BRPOP` (competing consumers pattern). Results are written to Redis keys and polled by the Connection Service.

This design:
- **Decouples** traffic rate from AI processing rate
- **Absorbs bursts** naturally (queue depth grows, then drains)
- **Eliminates retries** — no wasted calls, no thundering herd
- **Scales transparently** — add workers to increase throughput

## Key Design Decisions

1. **Microservices with Redis backbone** — Each service is independently deployable and scalable. Redis serves as the shared brain (cache, queue, storage) without adding heavy infrastructure like Kafka or RabbitMQ.

2. **Local policy evaluation** — The Connection Service reads policies from Redis cache and evaluates them in-process, avoiding a synchronous HTTP call to the Policy Service on every request (critical at 1000 req/sec).

3. **Queue over HTTP for AI** — Redis List as a work queue with competing consumers. Decouples traffic rate from AI rate, absorbs bursts, eliminates retry logic.

4. **Token bucket rate limiter** — Each AI worker self-limits to 100 req/sec with an async token bucket that blocks (not drops). Scale instances for more capacity.

5. **Graceful degradation** — When the AI queue depth exceeds a configurable threshold (default 2000), new connections receive a conservative score of 0.65 → alert. This ensures the system never blocks indefinitely or drops requests.

6. **Nginx API Gateway** — Single entry point with path-based routing. Injects `X-Request-ID` for tracing. In production, add rate limiting and TLS termination here.

7. **Stateless Connection Service** — All state lives in Redis. Enables horizontal scaling with zero coordination between instances.

## Known Limitations & Future Improvements

| Area | Current State | Production Improvement |
|------|--------------|----------------------|
| Policy ordering | First-match-wins, insertion order | Add `priority` field for deterministic ordering |
| Policy lookup | O(N) scan per connection | Build index by field/value for O(1) matching |
| Storage | Redis with default config, TTL-based eviction | Redis AOF/RDB for durability + PostgreSQL for history |
| AI model | Mock feature-based scorer | Replace with real ML inference (gRPC to TF Serving) |
| Authentication | None | JWT/API keys on the gateway |
| Observability | Python logging per service | Prometheus metrics, OpenTelemetry traces, ELK stack |
| Policy cache | Read from Redis on every request | Local in-memory cache with Redis pub/sub invalidation |
| Rate limiter | Independent token bucket per worker | Redis-based distributed token bucket for exact global limit |
| Testing | 57 unit/integration + load test | Add contract tests between services, chaos testing |
| Gateway | Basic Nginx routing | Add rate limiting, circuit breaker, TLS, request logging |

## Logging & Metrics (Production Guidance)

Each service uses structured Python logging. For production:

- **Centralized logging**: Ship container logs to ELK/Datadog via Filebeat or Fluentd
- **Prometheus metrics**: Add `prometheus_fastapi_instrumentator` to expose `/metrics` with request latency histograms, decision counters, and AI queue depth gauges
- **Alerting**: Configure alerts on AI queue depth > threshold, error rate spikes, and p99 latency increases
- **Distributed tracing**: Add OpenTelemetry SDK to propagate trace IDs across services via the `X-Request-ID` header that Nginx already injects
