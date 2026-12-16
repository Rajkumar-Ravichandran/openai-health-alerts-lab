from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from health_alerts_lab import store


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "alerts.sqlite3"
        self.env = patch.dict(os.environ, {"HEALTH_ALERTS_DB": str(self.db_path)})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.tempdir.cleanup()

    def test_delivery_is_idempotent_and_snapshot_can_be_saved(self) -> None:
        self.assertTrue(store.save_delivery("hook-1", "health.alert.triggered", "alert-1"))
        self.assertFalse(store.save_delivery("hook-1", "health.alert.triggered", "alert-1"))
        store.save_snapshot("hook-1", {"id": "alert-1", "measurement": {"value": 0.2}})
        delivery = store.list_deliveries()[0]
        self.assertEqual(delivery["state"], "processed")
        self.assertEqual(delivery["snapshot_json"], '{"id": "alert-1", "measurement": {"value": 0.2}}')
        self.assertIsNone(delivery["error"])

    def test_failed_delivery_can_be_retried_once(self) -> None:
        store.save_delivery("hook-2", "health.alert.triggered", "alert-2")
        store.save_error("hook-2", "temporary upstream failure")
        self.assertEqual(store.retry_delivery("hook-2"), "alert-2")
        delivery = store.list_deliveries()[0]
        self.assertEqual(delivery["state"], "pending")
        self.assertIsNone(delivery["error"])
        self.assertIsNone(store.retry_delivery("hook-2"))

    def test_errors_are_limited_to_500_characters(self) -> None:
        store.save_delivery("hook-3", "health.alert.triggered", "alert-3")
        store.save_error("hook-3", "x" * 600)
        self.assertEqual(len(store.list_deliveries()[0]["error"]), 500)


if __name__ == "__main__":
    unittest.main()
