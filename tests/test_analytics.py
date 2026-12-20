from __future__ import annotations

import math
import unittest
from typing import Any

from health_alerts_lab.analytics import analyze_snapshot


def snapshot(metric: str, value: float, threshold: float, **extra: object) -> dict[str, Any]:
    return {
        "id": "notification-1",
        "type": "triggered",
        "measurement": {"type": metric, "value": value, "threshold": threshold, **extra},
    }


class AnalyzeSnapshotTests(unittest.TestCase):
    def test_above_threshold_metrics(self) -> None:
        for metric in ("error_rate", "service_tier_fallback_rate"):
            with self.subTest(metric=metric):
                result = analyze_snapshot(snapshot(metric, 0.12, 0.10))
                self.assertTrue(result["threshold_condition_met"])
                self.assertAlmostEqual(result["breach_margin"], 0.02)

    def test_rate_limit_threshold_is_inclusive(self) -> None:
        result = analyze_snapshot(snapshot("rate_limit_utilization", 0.85, 0.85))
        self.assertTrue(result["threshold_condition_met"])
        self.assertEqual(result["breach_direction"], "at_or_above")

    def test_cache_hit_rate_breaches_below_threshold(self) -> None:
        result = analyze_snapshot(
            snapshot(
                "prompt_cache_hit_rate",
                0.42,
                0.60,
                input_token_count=500,
                cached_input_token_count=210,
            )
        )
        self.assertTrue(result["threshold_condition_met"])
        self.assertAlmostEqual(result["breach_margin"], 0.18)
        self.assertEqual(result["uncached_input_tokens"], 290)
        self.assertAlmostEqual(result["observed_rate"], 0.42)

    def test_equal_threshold_is_not_breach_for_strict_metrics(self) -> None:
        for metric in ("error_rate", "prompt_cache_hit_rate", "service_tier_fallback_rate"):
            with self.subTest(metric=metric):
                result = analyze_snapshot(snapshot(metric, 0.5, 0.5))
                self.assertFalse(result["threshold_condition_met"])

    def test_counts_are_checked_against_denominators(self) -> None:
        cases = [
            ("error_rate", {"request_count": 10, "error_count": 11}),
            ("prompt_cache_hit_rate", {"input_token_count": 10, "cached_input_token_count": 11}),
            ("service_tier_fallback_rate", {"eligible_attempt_count": 10, "fallback_count": 11}),
        ]
        for metric, counts in cases:
            with self.subTest(metric=metric), self.assertRaises(ValueError):
                analyze_snapshot(snapshot(metric, 0.2, 0.1, **counts))

    def test_rejects_non_finite_values_and_thresholds(self) -> None:
        for key in ("value", "threshold"):
            for number in (math.nan, math.inf, -math.inf):
                with self.subTest(key=key, number=number):
                    measurement = {"type": "error_rate", "value": 0.1, "threshold": 0.05, key: number}
                    with self.assertRaisesRegex(ValueError, rf"measurement\.{key}.*finite"):
                        analyze_snapshot({"measurement": measurement})

    def test_rejects_integers_that_overflow_to_infinity(self) -> None:
        with self.assertRaisesRegex(ValueError, "measurement.value.*finite"):
            analyze_snapshot(snapshot("error_rate", 10**400, 0.05))

    def test_rejects_boolean_and_out_of_range_values(self) -> None:
        for value in (True, -0.1, 1.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                analyze_snapshot(snapshot("error_rate", value, 0.1))

    def test_rejects_unknown_metric_and_missing_measurement(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported"):
            analyze_snapshot(snapshot("unknown", 0.1, 0.2))
        with self.assertRaisesRegex(ValueError, "measurement"):
            analyze_snapshot({})

    def test_source_measurement_is_retained(self) -> None:
        source = snapshot("error_rate", 0.2, 0.1, request_count=100, error_count=20)
        result = analyze_snapshot(source)
        self.assertIs(result["measurement"], source["measurement"])
        self.assertEqual(result["observed_rate"], 0.2)

    def test_rejects_non_numeric_and_boolean_measurements(self):
        for value in (True, False, "0.1", None):
            with self.subTest(value=value):
                measurement = {"type": "error_rate", "value": value, "threshold": 0.05}
                with self.assertRaisesRegex(ValueError, "measurement.value must be numeric"):
                    analyze_snapshot({"measurement": measurement})

    def test_rejects_integers_that_overflow_float_conversion(self):
        measurement = {"type": "error_rate", "value": 10**10000, "threshold": 0.05}
        with self.assertRaisesRegex(ValueError, "measurement.value must be a finite number"):
            analyze_snapshot({"measurement": measurement})


if __name__ == "__main__":
    unittest.main()
