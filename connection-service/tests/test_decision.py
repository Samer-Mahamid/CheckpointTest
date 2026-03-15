"""Unit tests for the decision logic (action_from_score thresholds)."""

import pytest
from app.decision import action_from_score


class TestActionFromScore:
    def test_high_score_blocks(self):
        assert action_from_score(0.85, has_alert_policy=False) == "block"
        assert action_from_score(0.95, has_alert_policy=False) == "block"
        assert action_from_score(1.0, has_alert_policy=False) == "block"

    def test_boundary_block(self):
        assert action_from_score(0.81, has_alert_policy=False) == "block"

    def test_exact_0_8_is_alert_not_block(self):
        """score > 0.8 blocks, so 0.8 exactly is alert."""
        assert action_from_score(0.8, has_alert_policy=False) == "alert"

    def test_mid_score_alerts(self):
        assert action_from_score(0.5, has_alert_policy=False) == "alert"
        assert action_from_score(0.65, has_alert_policy=False) == "alert"
        assert action_from_score(0.79, has_alert_policy=False) == "alert"

    def test_low_score_allows(self):
        assert action_from_score(0.1, has_alert_policy=False) == "allow"
        assert action_from_score(0.3, has_alert_policy=False) == "allow"
        assert action_from_score(0.49, has_alert_policy=False) == "allow"

    def test_zero_score_allows(self):
        assert action_from_score(0.0, has_alert_policy=False) == "allow"

    def test_low_score_with_alert_policy_stays_alert(self):
        """When a policy says alert, a low AI score confirms alert (not allow)."""
        assert action_from_score(0.3, has_alert_policy=True) == "alert"
        assert action_from_score(0.1, has_alert_policy=True) == "alert"
        assert action_from_score(0.0, has_alert_policy=True) == "alert"

    def test_high_score_overrides_alert_policy_to_block(self):
        assert action_from_score(0.85, has_alert_policy=True) == "block"

    def test_mid_score_with_alert_policy_keeps_alert(self):
        assert action_from_score(0.6, has_alert_policy=True) == "alert"
