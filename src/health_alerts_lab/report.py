"""Build a JSON or Markdown incident report from retained alert snapshots."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from .analytics import analyze_snapshot


def build_report(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    incidents = [analyze_snapshot(item) for item in snapshots]
    counts: dict[str, int] = {}
    for incident in incidents:
        key = incident["metric_type"]
        counts[key] = counts.get(key, 0) + 1
    breached = sum(incident["incident_active"] for incident in incidents)
    return {
        "incident_count": len(incidents),
        "active_incident_count": breached,
        "by_metric": dict(sorted(counts.items())),
        "incidents": incidents,
    }


def markdown(report: dict[str, Any]) -> str:
    lines = [
        "# OpenAI Health Alerts incident report",
        "",
        f"- Snapshots: {report['incident_count']}",
        f"- Active incidents: {report['active_incident_count']}",
        "",
        "| Status | Metric | Value | Threshold | Breach margin | Project | Model |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for item in report["incidents"]:
        dimensions = item.get("dimensions") or {}
        lines.append(
            "| {status} | {metric} | {value:.2%} | {threshold:.2%} | {margin:+.2%} | {project} | {model} |".format(
                status=item.get("status", "unknown"),
                metric=item["metric_type"],
                value=item["value"],
                threshold=item["threshold"],
                margin=item["breach_margin"],
                project=dimensions.get("project_id") or "—",
                model=dimensions.get("model") or "—",
            )
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON array of Health Alert snapshots")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--output", type=Path, help="Write report to a file instead of stdout")
    args = parser.parse_args()

    snapshots = json.loads(args.input.read_text())
    if not isinstance(snapshots, list):
        parser.error("input must contain a JSON array")
    report = build_report(snapshots)
    rendered = markdown(report) if args.format == "markdown" else json.dumps(report, indent=2)
    if args.output:
        _write_report(args.output, rendered)
    else:
        sys.stdout.write(rendered)


def _write_report(destination: Path, rendered: str) -> None:
    """Write a complete report atomically so failures do not truncate old output."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(rendered)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
