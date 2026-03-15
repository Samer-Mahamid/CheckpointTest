"""
Load test script — run against a live docker-compose deployment.

Usage (requires running services):
    python tests/test_load.py

Or with pytest (skipped by default):
    pytest tests/test_load.py -v -s -k "load" --override-ini="addopts="
"""

import asyncio
import time
import aiohttp

BASE_URL = "http://localhost:80"
POLICY_URL = "http://localhost:80"


async def post_connection(session: aiohttp.ClientSession, i: int) -> dict:
    payload = {
        "source_ip": f"192.168.1.{i % 256}",
        "destination_ip": "10.0.0.5",
        "destination_port": 443 if i % 3 != 0 else 9999,
        "protocol": "TCP" if i % 5 != 0 else "UDP",
        "timestamp": "2025-04-30T12:34:56Z",
    }
    async with session.post(f"{BASE_URL}/connections", json=payload) as resp:
        body = await resp.json()
        return {"status": resp.status, "body": body, "index": i}


async def run_sustained_baseline():
    """Send 200 req/sec for 5 seconds (1000 total)."""
    rate = 200
    duration = 5
    total = rate * duration

    print(f"Sustained baseline: {rate} req/sec for {duration}s ({total} total)")

    async with aiohttp.ClientSession() as session:
        start = time.time()
        tasks = []
        for i in range(total):
            tasks.append(asyncio.create_task(post_connection(session, i)))
            if (i + 1) % rate == 0:
                elapsed = time.time() - start
                expected = (i + 1) / rate
                if elapsed < expected:
                    await asyncio.sleep(expected - elapsed)

        results = await asyncio.gather(*tasks, return_exceptions=True)
        elapsed = time.time() - start

    errors = [r for r in results if isinstance(r, Exception)]
    successes = [r for r in results if not isinstance(r, Exception)]
    status_200 = [r for r in successes if r["status"] == 200]

    decisions = {}
    for r in status_200:
        d = r["body"]["decision"]
        decisions[d] = decisions.get(d, 0) + 1

    print(f"  Duration: {elapsed:.2f}s | Effective rate: {total/elapsed:.0f} req/s")
    print(f"  Success: {len(status_200)}/{total} | Errors: {len(errors)}")
    print(f"  Decisions: {decisions}")
    assert len(errors) == 0, f"Got {len(errors)} exceptions"
    assert len(status_200) == total


async def run_burst_peak():
    """Send 1000 requests as fast as possible (simulates burst)."""
    total = 1000
    print(f"\nBurst peak: {total} concurrent requests")

    async with aiohttp.ClientSession() as session:
        start = time.time()
        tasks = [
            asyncio.create_task(post_connection(session, i))
            for i in range(total)
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        elapsed = time.time() - start

    errors = [r for r in results if isinstance(r, Exception)]
    successes = [r for r in results if not isinstance(r, Exception)]
    status_200 = [r for r in successes if r["status"] == 200]

    decisions = {}
    for r in status_200:
        d = r["body"]["decision"]
        decisions[d] = decisions.get(d, 0) + 1

    print(f"  Duration: {elapsed:.2f}s | Effective rate: {total/elapsed:.0f} req/s")
    print(f"  Success: {len(status_200)}/{total} | Errors: {len(errors)}")
    print(f"  Decisions: {decisions}")
    assert len(errors) == 0
    assert len(status_200) == total


async def main():
    print("=== AI Firewall Load Test ===\n")

    print("Seeding policies...")
    async with aiohttp.ClientSession() as session:
        await session.post(f"{POLICY_URL}/policies", json={
            "policy_id": "P-LOAD-BLOCK",
            "conditions": [
                {"field": "destination_port", "operator": "==", "value": "9999"}
            ],
            "action": "block",
        })
        await session.post(f"{POLICY_URL}/policies", json={
            "policy_id": "P-LOAD-ALLOW",
            "conditions": [
                {"field": "destination_port", "operator": "==", "value": "443"},
                {"field": "protocol", "operator": "==", "value": "TCP"},
            ],
            "action": "allow",
        })
    print("Policies seeded.\n")

    await run_sustained_baseline()
    await run_burst_peak()

    print("\n=== All load tests passed ===")


if __name__ == "__main__":
    asyncio.run(main())
