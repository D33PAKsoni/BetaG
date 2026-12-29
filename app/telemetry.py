"""Zero-PII structured JSON telemetry for Cloud Logging & operational observability.

Strictly allowlists non-sensitive operational fields (latency, runtime mode,
agentic verification status, deterministic verdict/warning level, HTTP status).
NEVER logs raw user text, audio transcripts, screenshots, Pramaan IDs, OTPs,
URLs, or session tokens.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Literal

Severity = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

# Hard privacy allowlist — any key outside this set is dropped before emission.
_ALLOWED_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "status_code",
        "latency_ms",
        "language",
        "mode",
        "model_used",
        "has_image",
        "has_audio",
        "has_sample",
        "verifier_invoked",
        "verification_status",
        "trigger_count",
        "issues_corrected_count",
        "injection_cue_detected",
        "verdict",
        "display_status",
        "warning_level",
        "safety_priority",
        "reconciled_item_count",
        "tts_source",
        "tts_model",
        "reason",
        "error_type",
        "request_id",
    }
)


def _get_logger() -> logging.Logger:
    logger = logging.getLogger("betag.telemetry")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)
    return logger


def build_safe_log_payload(
    event: str,
    *,
    severity: Severity = "INFO",
    **fields: Any,
) -> dict[str, Any]:
    """Build a Cloud Logging–compatible JSON dict containing ONLY allowlisted fields."""
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "severity": severity,
        "component": "betag-api",
        "event": event,
    }
    for key, value in fields.items():
        if key not in _ALLOWED_FIELDS or value is None:
            continue
        if isinstance(value, (bool, int, float)):
            payload[key] = value
        elif isinstance(value, str):
            # Cap any string metadata conservatively so free-text can never sneak in
            payload[key] = value[:80]
    return payload


def log_event(event: str, *, severity: Severity = "INFO", **fields: Any) -> dict[str, Any]:
    """Emit a single-line structured JSON log record to stdout (Cloud Logging format)."""
    payload = build_safe_log_payload(event, severity=severity, **fields)
    logger = _get_logger()
    level = getattr(logging, severity, logging.INFO)
    logger.log(level, json.dumps(payload, ensure_ascii=True, separators=(",", ":")))
    return payload
