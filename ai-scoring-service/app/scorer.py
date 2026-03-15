import hashlib
import random

WELL_KNOWN_PORTS = {20, 21, 22, 25, 53, 80, 110, 143, 443, 465, 587, 993, 995, 3306, 5432}
INTERNAL_PREFIXES = (
    "10.", "172.16.", "172.17.", "172.18.", "172.19.", "172.20.",
    "172.21.", "172.22.", "172.23.", "172.24.", "172.25.", "172.26.",
    "172.27.", "172.28.", "172.29.", "172.30.", "172.31.", "192.168.",
)


def compute_anomaly_score(connection_data: dict) -> float:
    """
    Mock AI anomaly scorer. Produces a deterministic-ish score in [0, 1]
    based on connection features, with small random jitter to simulate
    real model inference variance.

    Higher score = more anomalous/suspicious.
    """
    score = 0.4

    dest_port = int(connection_data.get("destination_port", 0))
    source_ip = str(connection_data.get("source_ip", ""))
    dest_ip = str(connection_data.get("destination_ip", ""))
    protocol = str(connection_data.get("protocol", "")).upper()

    if dest_port not in WELL_KNOWN_PORTS:
        score += 0.15
    if dest_port > 10000:
        score += 0.1

    if source_ip.startswith(INTERNAL_PREFIXES):
        score -= 0.15
    else:
        score += 0.1

    if protocol == "UDP":
        score += 0.05
    elif protocol not in ("TCP", "UDP"):
        score += 0.2

    hash_input = f"{source_ip}:{dest_ip}:{dest_port}:{protocol}"
    hash_val = int(hashlib.sha256(hash_input.encode()).hexdigest()[:8], 16)
    noise = (hash_val % 200 - 100) / 1000.0
    score += noise

    score += random.uniform(-0.03, 0.03)

    return round(max(0.0, min(1.0, score)), 4)
