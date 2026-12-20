"""Persistence tests for the local webhook delivery inbox."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from health_alerts_lab.store import (
    list_deliveries,
    retry_delivery,
    save_delivery,
    save_error,
    save_snapshot,
)


class DeliveryStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "alerts.sqlite3"
        self.environment = patch.dict(os.environ, {"HEALTH_ALERTS_DB": str(self.database)})
        self.environment.start()

    def tearDown(self) -> None:
        self.environment.stop()
        self.temporary.cleanup()

    def test_delivery_id_is_idempotent_and_preserves_event(self) -> None:
        self.assertTrue(save_delivery("evt-1", "health.alert.triggered", "alert-1"))
        self.assertFalse(save_delivery("evt-1", "health.alert.triggered", "alert-1"))

        [delivery] = list_deliveries()
        self.assertEqual(delivery["webhook_id"], "evt-1")
        self.assertEqual(delivery["notification_id"], "alert-1")
        self.assertEqual(delivery["state"], "pending")

    def test_failed_delivery_can_be_retried_once(self) -> None:
        save_delivery("evt-2", "health.alert.resolved", "alert-2")
        save_error("evt-2", "temporary API failure")

        self.assertEqual(retry_delivery("evt-2"), "alert-2")
        self.assertIsNone(retry_delivery("evt-2"))
        [delivery] = list_deliveries()
        self.assertEqual(delivery["state"], "pending")
        self.assertIsNone(delivery["error"])

    def test_snapshot_marks_delivery_processed_and_clears_error(self) -> None:
        save_delivery("evt-3", "health.alert.triggered", "alert-3")
        save_error("evt-3", "temporary failure")
        snapshot = {"id": "alert-3", "measurement": {"value": 0.07}}

        save_snapshot("evt-3", snapshot)

        [delivery] = list_deliveries()
        self.assertEqual(delivery["state"], "processed")
        self.assertEqual(json.loads(delivery["snapshot_json"]), snapshot)
        self.assertIsNone(delivery["error"])


if __name__ == "__main__":
    unittest.main()
