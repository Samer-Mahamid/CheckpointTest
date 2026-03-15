"""Unit tests for the mock AI anomaly scorer."""

import pytest
from app.scorer import compute_anomaly_score


class TestAnomalyScorer:
    def test_score_in_valid_range(self):
        conn = {
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "destination_port": 443,
            "protocol": "TCP",
        }
        for _ in range(100):
            score = compute_anomaly_score(conn)
            assert 0.0 <= score <= 1.0

    def test_well_known_port_lower_score(self):
        base = {
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "protocol": "TCP",
        }
        scores_443 = [
            compute_anomaly_score({**base, "destination_port": 443})
            for _ in range(50)
        ]
        scores_high = [
            compute_anomaly_score({**base, "destination_port": 31337})
            for _ in range(50)
        ]
        avg_443 = sum(scores_443) / len(scores_443)
        avg_high = sum(scores_high) / len(scores_high)
        assert avg_443 < avg_high, f"Port 443 avg {avg_443} should be < high port avg {avg_high}"

    def test_internal_source_ip_lower_score(self):
        base = {"destination_ip": "10.0.0.5", "destination_port": 80, "protocol": "TCP"}
        scores_internal = [
            compute_anomaly_score({**base, "source_ip": "192.168.1.10"})
            for _ in range(50)
        ]
        scores_external = [
            compute_anomaly_score({**base, "source_ip": "203.0.113.50"})
            for _ in range(50)
        ]
        avg_int = sum(scores_internal) / len(scores_internal)
        avg_ext = sum(scores_external) / len(scores_external)
        assert avg_int < avg_ext, f"Internal avg {avg_int} should be < external avg {avg_ext}"

    def test_udp_slightly_higher_than_tcp(self):
        base = {
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "destination_port": 443,
        }
        scores_tcp = [
            compute_anomaly_score({**base, "protocol": "TCP"}) for _ in range(50)
        ]
        scores_udp = [
            compute_anomaly_score({**base, "protocol": "UDP"}) for _ in range(50)
        ]
        avg_tcp = sum(scores_tcp) / len(scores_tcp)
        avg_udp = sum(scores_udp) / len(scores_udp)
        assert avg_tcp < avg_udp, f"TCP avg {avg_tcp} should be < UDP avg {avg_udp}"

    def test_deterministic_base(self):
        """Same input should produce scores in a narrow band (only jitter varies)."""
        conn = {
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "destination_port": 443,
            "protocol": "TCP",
        }
        scores = [compute_anomaly_score(conn) for _ in range(100)]
        score_range = max(scores) - min(scores)
        assert score_range < 0.1, f"Score jitter too wide: {score_range}"

    def test_unknown_protocol_raises_score(self):
        base = {
            "source_ip": "192.168.1.10",
            "destination_ip": "10.0.0.5",
            "destination_port": 443,
        }
        scores_tcp = [
            compute_anomaly_score({**base, "protocol": "TCP"}) for _ in range(50)
        ]
        scores_weird = [
            compute_anomaly_score({**base, "protocol": "XYZZY"}) for _ in range(50)
        ]
        avg_tcp = sum(scores_tcp) / len(scores_tcp)
        avg_weird = sum(scores_weird) / len(scores_weird)
        assert avg_weird > avg_tcp
