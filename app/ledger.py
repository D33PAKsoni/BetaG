"""HMAC-signed, bounded ephemeral multi-turn Evidence Ledger for BetaG.

Design principles:
- Zero database persistence; signed token travels with client session state.
- Tampering with client JSON invalidates the HMAC signature so forged verdicts or
  injected items are ignored completely.
- Exact Pramaan ID identity is preserved via a per-session salted HMAC fingerprint
  (never relying on the last 4 masked digits and never retaining raw IDs).
- Bounded to at most MAX_LEDGER_RECORDS entries.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from typing import Any, Optional

from app.decision_engine import is_high_warning_item
from app.pii_masker import mask_identifier, redact_text, sanitize_url
from app.schemas import EvidenceItem, EvidenceQuality, LedgerRecord

MAX_LEDGER_RECORDS = 12
_EPHEMERAL_SECRET = secrets.token_bytes(32)


def _signing_key() -> bytes:
    env_secret = os.getenv("BETAG_SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    return _EPHEMERAL_SECRET


def new_session_salt() -> str:
    return secrets.token_hex(16)


def normalize_pramaan_id(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    if raw.startswith("FP_"):
        return raw
    norm = re.sub(r"[^A-Z0-9]", "", raw.upper())
    return norm or None


def make_id_fingerprint(session_salt: str, raw_pramaan_id: Optional[str]) -> Optional[str]:
    norm = normalize_pramaan_id(raw_pramaan_id)
    if not norm:
        return None
    if norm.startswith("FP_"):
        return norm[3:]
    digest = hmac.new(session_salt.encode("utf-8"), norm.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:16]


def sign_session_payload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_session_token(token: Optional[str]) -> Optional[dict[str, Any]]:
    if not isinstance(token, str) or not token or "." not in token:
        return None
    try:
        body, sig = token.rsplit(".", 1)
        expected = hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = body + ("=" * ((4 - len(body) % 4) % 4))
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        data = json.loads(decoded)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _dedup_key(rec: LedgerRecord) -> tuple[object, ...]:
    return (
        rec.id_fingerprint,
        None if rec.id_fingerprint else rec.pramaan_id_masked,
        (rec.date_str or "").strip().lower(),
        rec.year,
        rec.status_type,
        (rec.agency or "").strip().lower(),
        rec.asks_for_otp_or_pin,
        rec.asks_for_apk_or_remote_app,
        rec.asks_for_payment,
    )


def merge_evidence_into_ledger(
    existing_ledger: list[LedgerRecord],
    new_items: list[EvidenceItem],
    evidence_quality: EvidenceQuality,
    turn_number: int,
    session_salt: str,
) -> list[LedgerRecord]:
    """Merge newly extracted OFFICIAL/QUOTED pension items into bounded masked ledger.

    Suspicious/high-warning items are NOT merged into authoritative pension history
    so a scam SMS never poisons a legitimate multi-turn timeline.
    """
    merged = list(existing_ledger)
    seen = {_dedup_key(r) for r in merged}

    for item in new_items:
        if not item.is_pension_related:
            continue
        if item.source_kind not in {"OFFICIAL_MESSAGE_OR_DOCUMENT", "QUOTED_MESSAGE"}:
            continue
        # Only retain clear items for cross-turn reconciliation; keep partial/blurry out of verified ledger
        if evidence_quality != "CLEAR":
            continue
        # Keep ALL high-risk suspicious messages (OTP, APK, payment, .apk URL, urgent_threat + unfamiliar/shortener URL)
        # out of authoritative cross-turn certificate history
        if is_high_warning_item(item):
            continue

        fp = make_id_fingerprint(session_salt, item.pramaan_id)
        rec = LedgerRecord(
            turn_added=turn_number,
            date_str=item.date_str,
            year=item.year,
            timestamp_precision=item.timestamp_precision,
            id_fingerprint=fp,
            pramaan_id_masked=mask_identifier(item.pramaan_id),
            agency=redact_text(item.agency),
            raw_status_phrase_masked=redact_text(item.raw_status_phrase),
            status_type=item.status_type,
            source_kind=item.source_kind,
            is_pension_related=True,
            evidence_quality=evidence_quality,
            rejection_reason_masked=redact_text(item.rejection_reason),
            urls_sanitized=[sanitize_url(u) for u in item.urls],
            asks_for_otp_or_pin=False,
            asks_for_apk_or_remote_app=False,
            asks_for_payment=False,
            urgent_threat=item.urgent_threat,
            source_excerpt_masked=redact_text(item.source_excerpt),
        )
        key = _dedup_key(rec)
        if key not in seen:
            merged.append(rec)
            seen.add(key)

    if len(merged) > MAX_LEDGER_RECORDS:
        # Always preserve current-turn records first, then highest-year / most recent records
        merged.sort(key=lambda r: (1 if r.turn_added == turn_number else 0, r.year or 0, r.turn_added))
        merged = merged[-MAX_LEDGER_RECORDS:]

    return merged


def ledger_to_evidence_items(records: list[LedgerRecord]) -> list[tuple[EvidenceItem, Optional[str]]]:
    """Convert stored LedgerRecords to (EvidenceItem, masked_id_for_display) tuples.

    Encodes `pramaan_id = f'FP_{rec.id_fingerprint}'` when a fingerprint exists so
    decision_engine matches exact full-ID identity rather than last-4 digits!
    """
    out: list[tuple[EvidenceItem, Optional[str]]] = []
    for rec in records:
        internal_id = f"FP_{rec.id_fingerprint}" if rec.id_fingerprint else None
        out.append(
            (
                EvidenceItem(
                    date_str=rec.date_str,
                    year=rec.year,
                    timestamp_precision=rec.timestamp_precision,
                    pramaan_id=internal_id,
                    agency=rec.agency,
                    raw_status_phrase=rec.raw_status_phrase_masked,
                    status_type=rec.status_type,
                    source_kind=rec.source_kind,
                    is_pension_related=rec.is_pension_related,
                    rejection_reason=rec.rejection_reason_masked,
                    urls=list(rec.urls_sanitized),
                    asks_for_otp_or_pin=rec.asks_for_otp_or_pin,
                    asks_for_apk_or_remote_app=rec.asks_for_apk_or_remote_app,
                    asks_for_payment=rec.asks_for_payment,
                    urgent_threat=rec.urgent_threat,
                    source_excerpt=rec.source_excerpt_masked,
                ),
                rec.pramaan_id_masked,
            )
        )
    return out
