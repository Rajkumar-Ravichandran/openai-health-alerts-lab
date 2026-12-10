"""Small SQLite inbox with webhook-id idempotency."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any


def database_path() -> Path:
    return Path(os.environ.get("HEALTH_ALERTS_DB", "health-alerts.sqlite3"))


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(database_path(), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS deliveries (
            webhook_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            notification_id TEXT NOT NULL,
            received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            state TEXT NOT NULL DEFAULT 'pending',
            snapshot_json TEXT,
            error TEXT
        )"""
    )
    return db


def save_delivery(webhook_id: str, event_type: str, notification_id: str) -> bool:
    """Persist a delivery before acknowledgement; return false for duplicates."""
    with connect() as db:
        cursor = db.execute(
            "INSERT OR IGNORE INTO deliveries(webhook_id,event_type,notification_id) VALUES(?,?,?)",
            (webhook_id, event_type, notification_id),
        )
        return cursor.rowcount == 1


def save_snapshot(webhook_id: str, snapshot: dict[str, Any]) -> None:
    with connect() as db:
        db.execute(
            "UPDATE deliveries SET state='processed', snapshot_json=?, error=NULL WHERE webhook_id=?",
            (json.dumps(snapshot), webhook_id),
        )


def save_error(webhook_id: str, message: str) -> None:
    with connect() as db:
        db.execute(
            "UPDATE deliveries SET state='failed', error=? WHERE webhook_id=?",
            (message[:500], webhook_id),
        )


def list_deliveries() -> list[dict[str, Any]]:
    with connect() as db:
        rows = db.execute("SELECT * FROM deliveries ORDER BY received_at DESC").fetchall()
    return [dict(row) for row in rows]


def retry_delivery(webhook_id: str) -> str | None:
    """Requeue a failed fetch once; return its notification ID."""
    with connect() as db:
        row = db.execute(
            "SELECT notification_id FROM deliveries WHERE webhook_id=? AND state='failed'",
            (webhook_id,),
        ).fetchone()
        if row is None:
            return None
        db.execute(
            "UPDATE deliveries SET state='pending', error=NULL WHERE webhook_id=?",
            (webhook_id,),
        )
        return str(row["notification_id"])
