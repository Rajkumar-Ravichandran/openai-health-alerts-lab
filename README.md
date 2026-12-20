# OpenAI Health Alerts Lab

A small event ingestion and operational analytics project for OpenAI API Health Alerts. It demonstrates signature verification, durable idempotent webhook intake, Admin API snapshot retrieval, and transparent incident metrics.

OpenAI introduced Health Alerts in its API platform in December 2026. A webhook includes event metadata and a notification ID; the receiver must fetch the immutable snapshot to get the actual measurement, threshold, time window, and affected traffic dimensions. This project handles that flow without sending alert data to an LLM.

## What it demonstrates

- Verifies the raw request through the official OpenAI Python SDK `webhooks.unwrap` helper.
- Limits webhook request bodies to 1 MiB while streaming, before signature verification.
- Uses `webhook-id` as an idempotency key and stores the verified event in SQLite before returning `202`.
- Retrieves organization or project scoped alert snapshots with a separate organization Admin API key.
- Computes a direction-aware threshold margin for error rate, prompt cache hit rate, rate limit utilization, and service tier fallback rate.
- Preserves the source measurement and traffic dimensions in JSON output so derived values remain auditable.
- Runs the sample report locally without any OpenAI credentials.

## Run the fixture report

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
health-alerts-report examples/health-alerts.json
health-alerts-report examples/health-alerts.json --format json --output report.json
```

## Run the webhook receiver

Set secrets in the process environment or a local, untracked `.env` loader of your choice. Never commit signing secrets or Admin API keys.

```bash
export OPENAI_WEBHOOK_SECRET='whsec_...'
export OPENAI_ADMIN_KEY='...'
export HEALTH_ALERTS_OPERATOR_TOKEN='a-long-random-secret'
# For project-owned rules also set:
# export OPENAI_ALERT_SCOPE=project
# export OPENAI_ALERT_PROJECT_ID=proj_...
# Optional: export HEALTH_ALERTS_DB=/var/lib/health-alerts/alerts.sqlite3
uvicorn health_alerts_lab.app:app --host 127.0.0.1 --port 8000
```

Configure the webhook URL as `https://<your-host>/webhooks/openai` and subscribe it to `health.alert.triggered` and `health.alert.resolved`. The process needs network access to the OpenAI Admin API. Run behind an HTTPS reverse proxy in a real deployment. Check `GET /health` for liveness. Inspect `GET /deliveries` with `Authorization: Bearer $HEALTH_ALERTS_OPERATOR_TOKEN`; retry a failed snapshot fetch with `POST /deliveries/{webhook_id}/retry` using the same operator token.

The SQLite inbox is committed before the webhook receives its success response. Snapshot retrieval runs after acknowledgement; a retrieval problem is recorded as `failed` on that delivery. This demonstration uses FastAPI's in-process background tasks, so deploy it as a single receiver process and add a durable queue/worker before relying on it for production paging. SQLite is intended for a local demonstration, not a multi-replica production database.

## Metric interpretation

Threshold values are fractions (`0.05` means 5%). The project orients `breach_margin` so a positive result means the observed value crossed the alert threshold: above-threshold metrics use `value - threshold`, while prompt cache hit rate uses `threshold - value`. Rate-limit conditions use the configured consecutive-minute rule in addition to utilization. The report retains the API-provided state and measurements; it does not try to recreate alert evaluation or infer recovery from a single snapshot.

## Development

```bash
pip install -e '.[dev]'
python -m unittest discover -s tests -v
```

Synthetic examples follow the snapshot field shapes documented by OpenAI and contain no production traffic or credentials. Webhook signature verification requires a real configured webhook secret; all fixture analytics can be run offline.

The unit tests use synthetic snapshots and a temporary SQLite database. They do not need API credentials or network access.

## References

- [OpenAI Health Alerts guide](https://developers.openai.com/api/docs/guides/health-alerts)
- [OpenAI webhook verification guide](https://developers.openai.com/api/docs/guides/webhooks)
- [Python SDK `webhooks.unwrap` reference](https://developers.openai.com/api/reference/python/resources/webhooks/methods/unwrap)
