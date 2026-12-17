from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from health_alerts_lab.report import _write_report, build_report, markdown


class ReportTests(unittest.TestCase):
    def test_output_creates_parent_and_replaces_complete_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "nested" / "report.json"
            destination.parent.mkdir()
            destination.write_text("old report", encoding="utf-8")

            _write_report(destination, '{"complete": true}')

            self.assertEqual(destination.read_text(encoding="utf-8"), '{"complete": true}')
            self.assertEqual(list(destination.parent.iterdir()), [destination])

    def test_failed_write_preserves_existing_report_and_cleans_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "report.json"
            destination.write_text("previous report", encoding="utf-8")

            with patch("health_alerts_lab.report.os.replace", side_effect=OSError("disk error")):
                with self.assertRaisesRegex(OSError, "disk error"):
                    _write_report(destination, '{"complete": true}')

            self.assertEqual(destination.read_text(encoding="utf-8"), "previous report")
            self.assertEqual(list(Path(temp_dir).iterdir()), [destination])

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
