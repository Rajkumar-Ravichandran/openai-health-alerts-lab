"""FastAPI receiver for verified OpenAI Health Alert webhook deliveries."""

from __future__ import annotations

import json
import os
import secrets
import urllib.error
import urllib.request
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from openai import OpenAI

from .analytics import analyze_snapshot
from .request_body import MAX_WEBHOOK_BODY_BYTES, RequestBodyTooLarge, read_bounded_body
from .store import list_deliveries, retry_delivery, save_delivery, save_error, save_snapshot

app = FastAPI(title="OpenAI Health Alerts Lab", version="0.1.0")


def _openai_client() -> OpenAI:
    # The SDK verifier uses the webhook secret passed to unwrap, not this placeholder API key.
    return OpenAI(api_key=os.environ.get("OPENAI_API_KEY", "webhook-verification-only"))


def _retrieve_notification(notification_id: str) -> dict[str, Any]:
    admin_key = os.environ.get("OPENAI_ADMIN_KEY")
    if not admin_key:
        raise RuntimeError("OPENAI_ADMIN_KEY is required to retrieve alert snapshots")
    scope = os.environ.get("OPENAI_ALERT_SCOPE", "organization")
    if scope == "organization":
        path = f"/v1/organization/health/alerts/{notification_id}"
    elif scope == "project":
        project_id = os.environ.get("OPENAI_ALERT_PROJECT_ID")
        if not project_id:
            raise RuntimeError("OPENAI_ALERT_PROJECT_ID is required for project-scoped alerts")
        path = f"/v1/organization/projects/{project_id}/health/alerts/{notification_id}"
    else:
        raise RuntimeError("OPENAI_ALERT_SCOPE must be 'organization' or 'project'")

    request = urllib.request.Request(
        f"https://api.openai.com{path}",
        headers={"Authorization": f"Bearer {admin_key}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())


def _process_delivery(webhook_id: str, notification_id: str) -> None:
    try:
        snapshot = _retrieve_notification(notification_id)
        analyze_snapshot(snapshot)
        save_snapshot(webhook_id, snapshot)
    except Exception as exc:  # Persist failure for inspection and operator retry.
        save_error(webhook_id, str(exc))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhooks/openai", status_code=202)
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    webhook_id: str | None = Header(default=None, alias="webhook-id"),
) -> dict[str, Any]:
    secret = os.environ.get("OPENAI_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook verification is not configured")
    if not webhook_id:
        raise HTTPException(status_code=400, detail="Missing webhook-id header")

    try:
        raw_body = await read_bounded_body(request.stream(), MAX_WEBHOOK_BODY_BYTES)
    except RequestBodyTooLarge as exc:
        raise HTTPException(status_code=413, detail="Webhook request body is too large") from exc

    try:
        event = _openai_client().webhooks.unwrap(
            raw_body, request.headers, secret=secret
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook signature or payload") from exc

    event_data = event.get("data", {}) if isinstance(event, dict) else getattr(event, "data", {})
    event_type = event.get("type") if isinstance(event, dict) else getattr(event, "type", None)
    notification_id = event_data.get("id") if isinstance(event_data, dict) else getattr(event_data, "id", None)
    if event_type not in {"health.alert.triggered", "health.alert.resolved"} or not notification_id:
        raise HTTPException(status_code=400, detail="Unsupported event or missing notification ID")

    try:
        inserted = save_delivery(webhook_id, event_type, notification_id)
    except Exception as exc:
        # Return a non-2xx response so the provider can retry an event that was not stored.
        raise HTTPException(status_code=503, detail="Webhook storage is unavailable") from exc
    if inserted:
        background_tasks.add_task(_process_delivery, webhook_id, notification_id)
    return {"accepted": True, "duplicate": not inserted}


def _require_operator(authorization: str | None) -> None:
    expected = os.environ.get("HEALTH_ALERTS_OPERATOR_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Operator access is not configured")
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/deliveries")
def deliveries(authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    _require_operator(authorization)
    return list_deliveries()


@app.post("/deliveries/{webhook_id}/retry", status_code=202)
def retry_failed_delivery(
    webhook_id: str,
    background_tasks: BackgroundTasks,
    authorization: str | None = Header(default=None),
) -> dict[str, bool]:
    _require_operator(authorization)
    notification_id = retry_delivery(webhook_id)
    if notification_id is None:
        raise HTTPException(status_code=404, detail="No failed delivery with that ID")
    background_tasks.add_task(_process_delivery, webhook_id, notification_id)
    return {"queued": True}
