import math
import unittest

from health_alerts_lab.analytics import analyze_snapshot


class AnalyzeSnapshotTests(unittest.TestCase):
    def test_rejects_non_finite_values_and_thresholds(self):
        for key in ("value", "threshold"):
            for number in (math.nan, math.inf, -math.inf):
                with self.subTest(key=key, number=number):
                    measurement = {
                        "type": "error_rate",
                        "value": 0.1,
                        "threshold": 0.05,
                        key: number,
                    }
                    with self.assertRaisesRegex(ValueError, f"measurement\\.{key}.*finite"):
                        analyze_snapshot({"measurement": measurement})

    def test_computes_breach_metrics_for_finite_values(self):
        result = analyze_snapshot(
            {
                "type": "triggered",
                "measurement": {"type": "error_rate", "value": 0.06, "threshold": 0.05},
            }
        )

        self.assertTrue(result["threshold_condition_met"])
        self.assertAlmostEqual(result["breach_margin"], 0.01)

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
