"""Unit tests for the policy evaluation logic (pure functions, no I/O)."""

import pytest
from app.policy_evaluator import evaluate_condition, evaluate_policy, find_matching_policy


SAMPLE_CONNECTION = {
    "source_ip": "192.168.1.10",
    "destination_ip": "10.0.0.5",
    "destination_port": 443,
    "protocol": "TCP",
}


class TestEvaluateCondition:
    def test_equals_string_match(self):
        cond = {"field": "source_ip", "operator": "==", "value": "192.168.1.10"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_equals_string_no_match(self):
        cond = {"field": "source_ip", "operator": "==", "value": "10.0.0.1"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is False

    def test_not_equals(self):
        cond = {"field": "protocol", "operator": "!=", "value": "UDP"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_equals_port_as_string(self):
        cond = {"field": "destination_port", "operator": "==", "value": "443"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_greater_than(self):
        cond = {"field": "destination_port", "operator": ">", "value": "80"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_less_than(self):
        cond = {"field": "destination_port", "operator": "<", "value": "80"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is False

    def test_greater_equal(self):
        cond = {"field": "destination_port", "operator": ">=", "value": "443"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_less_equal(self):
        cond = {"field": "destination_port", "operator": "<=", "value": "443"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_in_operator(self):
        cond = {"field": "protocol", "operator": "in", "value": "TCP,UDP"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_in_operator_no_match(self):
        cond = {"field": "protocol", "operator": "in", "value": "UDP,ICMP"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is False

    def test_not_in_operator(self):
        cond = {"field": "protocol", "operator": "not_in", "value": "UDP,ICMP"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is True

    def test_not_in_operator_no_match(self):
        cond = {"field": "protocol", "operator": "not_in", "value": "TCP,UDP"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is False

    def test_missing_field_returns_false(self):
        cond = {"field": "nonexistent", "operator": "==", "value": "x"}
        assert evaluate_condition(cond, SAMPLE_CONNECTION) is False


class TestEvaluatePolicy:
    def test_all_conditions_match(self):
        policy = {
            "policy_id": "P-001",
            "conditions": [
                {"field": "destination_port", "operator": "==", "value": "443"},
                {"field": "source_ip", "operator": "==", "value": "192.168.1.10"},
            ],
            "action": "block",
        }
        assert evaluate_policy(policy, SAMPLE_CONNECTION) is True

    def test_partial_match_returns_false(self):
        policy = {
            "policy_id": "P-001",
            "conditions": [
                {"field": "destination_port", "operator": "==", "value": "443"},
                {"field": "source_ip", "operator": "==", "value": "10.0.0.99"},
            ],
            "action": "block",
        }
        assert evaluate_policy(policy, SAMPLE_CONNECTION) is False

    def test_empty_conditions_matches_everything(self):
        policy = {"policy_id": "P-000", "conditions": [], "action": "allow"}
        assert evaluate_policy(policy, SAMPLE_CONNECTION) is True

    def test_not_equals_condition(self):
        policy = {
            "policy_id": "P-003",
            "conditions": [
                {"field": "destination_port", "operator": "!=", "value": "443"},
                {"field": "source_ip", "operator": "==", "value": "192.168.1.10"},
            ],
            "action": "block",
        }
        assert evaluate_policy(policy, SAMPLE_CONNECTION) is False


class TestFindMatchingPolicy:
    def test_first_match_wins(self):
        policies = [
            {
                "policy_id": "P-ALLOW",
                "conditions": [
                    {"field": "destination_port", "operator": "==", "value": "443"}
                ],
                "action": "allow",
            },
            {
                "policy_id": "P-BLOCK",
                "conditions": [
                    {"field": "destination_port", "operator": "==", "value": "443"}
                ],
                "action": "block",
            },
        ]
        result = find_matching_policy(policies, SAMPLE_CONNECTION)
        assert result["policy_id"] == "P-ALLOW"

    def test_no_match_returns_none(self):
        policies = [
            {
                "policy_id": "P-001",
                "conditions": [
                    {"field": "destination_port", "operator": "==", "value": "9999"}
                ],
                "action": "block",
            },
        ]
        assert find_matching_policy(policies, SAMPLE_CONNECTION) is None

    def test_empty_policies_returns_none(self):
        assert find_matching_policy([], SAMPLE_CONNECTION) is None

    def test_skips_non_matching_finds_match(self):
        policies = [
            {
                "policy_id": "P-MISS",
                "conditions": [
                    {"field": "source_ip", "operator": "==", "value": "10.0.0.99"}
                ],
                "action": "block",
            },
            {
                "policy_id": "P-HIT",
                "conditions": [
                    {"field": "protocol", "operator": "==", "value": "TCP"}
                ],
                "action": "alert",
            },
        ]
        result = find_matching_policy(policies, SAMPLE_CONNECTION)
        assert result["policy_id"] == "P-HIT"
