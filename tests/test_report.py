from __future__ import annotations

import unittest

from health_alerts_lab.report import build_report, markdown


class ReportTests(unittest.TestCase):
    def test_summary_counts_incidents_by_metric(self) -> None:
        snapshots = [
            {"type": "triggered", "dimensions": {"project_id": "proj_demo", "model": "gpt-test"}, "measurement": {"type": "error_rate", "value": 0.2, "threshold": 0.1}},
            {"type": "resolved", "dimensions": {}, "measurement": {"type": "prompt_cache_hit_rate", "value": 0.8, "threshold": 0.7}},
        ]
        report = build_report(snapshots)
        self.assertEqual(report["incident_count"], 2)
        self.assertEqual(report["active_incident_count"], 1)
        self.assertEqual(report["by_metric"], {"error_rate": 1, "prompt_cache_hit_rate": 1})

    def test_markdown_includes_scope_and_percentages(self) -> None:
        report = build_report([{
            "type": "triggered",
            "dimensions": {"project_id": "proj_demo", "model": "gpt-test"},
            "measurement": {"type": "error_rate", "value": 0.12, "threshold": 0.10},
        }])
        rendered = markdown(report)
        self.assertIn("12.00%", rendered)
        self.assertIn("+2.00%", rendered)
        self.assertIn("proj_demo", rendered)
        self.assertIn("gpt-test", rendered)


if __name__ == "__main__":
    unittest.main()
