"""Normalize Health Alert snapshots into auditable incident summaries."""

from __future__ import annotations

from math import isfinite
from typing import Any

# Alerts breach above their threshold except cache hit rate, which breaches below it.
_BREACH_DIRECTION = {
    "error_rate": "above",
    "prompt_cache_hit_rate": "below",
    "rate_limit_utilization": "at_or_above",
    "service_tier_fallback_rate": "above",
}


def analyze_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return deterministic derived metrics while preserving the source measurement."""
    measurement = snapshot.get("measurement")
    if not isinstance(measurement, dict):
        raise ValueError("snapshot.measurement must be an object")

    kind = measurement.get("type")
    if kind not in _BREACH_DIRECTION:
        raise ValueError(f"unsupported measurement type: {kind!r}")
    value = _number(measurement, "value")
    threshold = _number(measurement, "threshold")
    if not 0 <= value <= 1 or not 0 <= threshold <= 1:
        raise ValueError("alert values and thresholds must be fractions between 0 and 1")
    margin = threshold - value if kind == "prompt_cache_hit_rate" else value - threshold

    result: dict[str, Any] = {
        "notification_id": snapshot.get("id"),
        "alert_rule_id": snapshot.get("alert_rule_id"),
        "status": snapshot.get("type"),
        "occurred_at": snapshot.get("occurred_at"),
        "window": snapshot.get("window"),
        "dimensions": snapshot.get("dimensions", {}),
        "metric_type": kind,
        "value": value,
        "threshold": threshold,
        "breach_direction": _BREACH_DIRECTION[kind],
        "breach_margin": round(margin, 8),
        "threshold_condition_met": (
            value < threshold if kind == "prompt_cache_hit_rate"
            else value >= threshold if kind == "rate_limit_utilization"
            else value > threshold
        ),
        "incident_active": snapshot.get("type") == "triggered",
        "measurement": measurement,
    }

    if kind == "error_rate":
        _validate_optional_counts(measurement, "request_count", "error_count")
        if "request_count" in measurement and "error_count" in measurement:
            requests, errors = measurement["request_count"], measurement["error_count"]
            if errors > requests:
                raise ValueError("error_count cannot exceed request_count")
            result["observed_rate"] = errors / requests if requests else None
    elif kind == "prompt_cache_hit_rate":
        if "input_token_count" in measurement and "cached_input_token_count" in measurement:
            total = _count(measurement, "input_token_count", positive=True)
            cached = _count(measurement, "cached_input_token_count")
            if cached > total:
                raise ValueError("cached_input_token_count cannot exceed input_token_count")
            result["uncached_input_tokens"] = total - cached
            result["observed_rate"] = cached / total
    elif kind == "rate_limit_utilization":
        if "consecutive_minutes" in measurement:
            result["consecutive_minutes"] = _count(measurement, "consecutive_minutes", positive=True)
    elif kind == "service_tier_fallback_rate":
        if "eligible_attempt_count" in measurement and "fallback_count" in measurement:
            eligible = _count(measurement, "eligible_attempt_count", positive=True)
            fallbacks = _count(measurement, "fallback_count")
            if fallbacks > eligible:
                raise ValueError("fallback_count cannot exceed eligible_attempt_count")
            result["observed_rate"] = fallbacks / eligible

    return result


def _number(data: dict[str, Any], key: str) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"measurement.{key} must be numeric")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"measurement.{key} must be a finite number") from error
    if not isfinite(number):
        raise ValueError(f"measurement.{key} must be a finite number")
    return number


def _count(data: dict[str, Any], key: str, *, positive: bool = False) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < (1 if positive else 0):
        qualifier = "positive" if positive else "non-negative"
        raise ValueError(f"measurement.{key} must be a {qualifier} integer")
    return value


def _validate_optional_counts(data: dict[str, Any], denominator: str, numerator: str) -> None:
    if denominator in data:
        _count(data, denominator, positive=True)
    if numerator in data:
        _count(data, numerator)
