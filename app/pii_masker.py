"""Privacy-conscious PII masking & URL sanitization helpers for BetaG.

Masks Aadhaar numbers, numeric/alphanumeric PPO & bank account numbers (without
mangling ordinary phrases like 'PPO details'), Indian phone numbers, OTPs/PINs
including compact formats ('OTP:123456', 'PIN=9876') and Devanagari digits
('ओटीपी:१२३४५६'), Pramaan IDs, and URL query/fragment parameters.
"""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

from app.schemas import EvidenceItem, MaskedEvidenceItem

# Pramaan IDs like JP2025-4491, JP2025A-4491, PRAMAAN-123456, DLC-998877
_PRAMAAN_RE = re.compile(
    r"\b((?:JP|PRAMAAN|DLC)[A-Z0-9]*[-_/]?[A-Z0-9]{4,})\b",
    re.IGNORECASE,
)

# 12-digit Aadhaar (optionally grouped as 4-4-4 with spaces/hyphens/dots, or attached to prefixes like UID_234567890123; ASCII or Devanagari)
_AADHAAR_RE = re.compile(
    r"(?<![0-9\u0966-\u096f])([0-9\u0966-\u096f]{4})[\s.\-]+([0-9\u0966-\u096f]{4})[\s.\-]+([0-9\u0966-\u096f]{4})(?![0-9\u0966-\u096f])"
    r"|(?<![0-9\u0966-\u096f])([0-9\u0966-\u096f]{12})(?![0-9\u0966-\u096f])"
)

# Alphanumeric PPO / account numbers ONLY when containing at least 2 digits
# so ordinary prose like "PPO details" is never mangled.
_PPO_PREFIX_RE = re.compile(
    r"\b(PPO(?:\s*(?:No\.?|Number|#|:))*\s+)((?=[A-Z0-9/\-]*\d[A-Z0-9/\-]*\d)[A-Z0-9/\-]{6,})\b",
    re.IGNORECASE,
)
_LONG_DIGITS_RE = re.compile(r"\b\d{9,18}\b")

# 10-digit Indian mobile numbers starting with 6-9 (optional +91)
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b([6-9]\d{5})(\d{4})\b")

# URLs embedded in free text (with or without scheme, including www. and all known shorteners)
_URL_IN_TEXT_RE = re.compile(
    r"(https?://[^\s,;\"'<>]+"
    r"|\bwww\.[^\s,;\"'<>]+"
    r"|\b(?:bit\.ly|tinyurl\.com|t\.co|rb\.gy|cutt\.ly|goo\.gl|shorturl\.at|is\.gd|ow\.ly)/[^\s,;\"'<>]+)",
    re.IGNORECASE,
)

# OTP / PIN / CVV / passcode codes (supports ASCII & Devanagari keywords + digits, intermediate phrasing, parentheses, compact delimiters)
_DEV_OR_ASC_DIGIT = r"[0-9\u0966-\u096f]"
_OTP_AFTER_RE = re.compile(
    rf"(?i)((?:(?<![A-Za-z])(?:OTP|MPIN|PIN|passcode|verification\s+code|security\s+code)(?![A-Za-z])|ओटीपी|पिन)"
    rf"(?:\s+(?:for|to|of|is|hai|है|no\.?|number|code|[A-Za-z]{{1,16}})){{0,5}}\s*[:=\-\(\s]\s*)({_DEV_OR_ASC_DIGIT}{{4,8}})(?![0-9\u0966-\u096f])"
)
_CVV_AFTER_RE = re.compile(
    rf"(?i)((?<![A-Za-z])CVV(?![A-Za-z])(?:\s*(?:is|hai|है|no\.?|number|code))*\s*[:=\-\(\s]\s*)({_DEV_OR_ASC_DIGIT}{{3,4}})(?![0-9\u0966-\u096f])"
)
_OTP_BEFORE_RE = re.compile(
    rf"(?i)(?<![0-9\u0966-\u096f])({_DEV_OR_ASC_DIGIT}{{4,8}})(\s+(?:is\s+your|is\s+the|aapka)(?:\s+[A-Za-z]{{1,16}}){{0,3}}\s+(?:OTP|MPIN|PIN|passcode|verification\s+code|ओटीपी|पिन))"
)


def mask_identifier(value: Optional[str]) -> Optional[str]:
    """Return a masked identifier keeping only the last 4 alphanumeric characters."""
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    # Never expose internal HMAC fingerprints as fake IDs
    if cleaned.startswith("FP_"):
        return f"XXXX{cleaned[-4:]}"
    alnum_chars = [c for c in cleaned if c.isalnum()]
    if len(alnum_chars) <= 4:
        return "XXXX"
    tail = "".join(alnum_chars[-4:])
    return f"XXXX{tail}"


def sanitize_url(url: str) -> str:
    """Strip query parameters and fragments from a URL so tokens/PPO/Aadhaar never leak."""
    raw = url.strip()
    if not raw:
        return ""
    has_scheme = bool(re.match(r"^https?://", raw, re.IGNORECASE))
    candidate = raw if has_scheme else f"http://{raw}"
    try:
        parts = urlsplit(candidate)
        if not parts.netloc:
            return "[link-redacted]"
        had_sensitive_tail = bool(parts.query or parts.fragment)
        base = urlunsplit((parts.scheme if has_scheme else "", parts.netloc, parts.path, "", ""))
        if not has_scheme:
            base = base.lstrip("/")
        if had_sensitive_tail:
            return f"{base}?[query-redacted]"
        return base
    except Exception:
        return "[link-redacted]"


def _mask_pramaan(match: re.Match[str]) -> str:
    return mask_identifier(match.group(1)) or "XXXX"


def _mask_aadhaar(match: re.Match[str]) -> str:
    raw = match.group(0)
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12:
        return f"XXXX-XXXX-{digits[-4:]}"
    return raw


def _mask_ppo(match: re.Match[str]) -> str:
    return f"{match.group(1)}{mask_identifier(match.group(2)) or 'XXXX'}"


def _mask_long_digits(match: re.Match[str]) -> str:
    return f"XXXX{match.group(0)[-4:]}"


def _mask_phone(match: re.Match[str]) -> str:
    return f"XXXXXX{match.group(2)}"


def redact_text(text: Optional[str]) -> Optional[str]:
    """Redact Indian pension PII, compact/Devanagari OTPs/PINs/CVVs, and URL query params."""
    if text is None:
        return None
    result = _URL_IN_TEXT_RE.sub(lambda m: sanitize_url(m.group(1)), text)
    result = _OTP_AFTER_RE.sub(lambda m: f"{m.group(1)}[OTP-REDACTED]", result)
    result = _CVV_AFTER_RE.sub(lambda m: f"{m.group(1)}[OTP-REDACTED]", result)
    result = _OTP_BEFORE_RE.sub(lambda m: f"[OTP-REDACTED]{m.group(2)}", result)
    result = _PPO_PREFIX_RE.sub(_mask_ppo, result)
    result = _PRAMAAN_RE.sub(_mask_pramaan, result)
    result = _AADHAAR_RE.sub(_mask_aadhaar, result)
    result = _PHONE_RE.sub(_mask_phone, result)
    result = _LONG_DIGITS_RE.sub(_mask_long_digits, result)
    return result


def assert_safe_for_sharing(text: str, strip_urls: bool = False) -> str:
    """Sanitize spoken text or trusted-person handoff text so no PII/OTP/links leak."""
    normalized = re.sub(r"\s{2,}", " ", text or "").strip()
    safe = redact_text(normalized) or ""
    if strip_urls:
        safe = _URL_IN_TEXT_RE.sub("[link removed]", safe)
    return re.sub(r"\s{2,}", " ", safe).strip()


def mask_evidence_item(item: EvidenceItem) -> MaskedEvidenceItem:
    """Convert an EvidenceItem into a PII-masked, URL-sanitized representation."""
    flags: list[str] = []
    if item.asks_for_otp_or_pin:
        flags.append("asks_for_otp_or_pin")
    if item.asks_for_apk_or_remote_app:
        flags.append("asks_for_apk_or_remote_app")
    if item.asks_for_payment:
        flags.append("asks_for_payment")
    if item.urgent_threat:
        flags.append("urgent_threat")

    masked_id = (
        mask_identifier(item.pramaan_id)
        if item.pramaan_id and not item.pramaan_id.startswith("FP_")
        else None
    )

    return MaskedEvidenceItem(
        date_str=item.date_str,
        year=item.year,
        timestamp_precision=item.timestamp_precision,
        pramaan_id_masked=masked_id,
        agency=redact_text(item.agency),
        raw_status_phrase=redact_text(item.raw_status_phrase),
        status_type=item.status_type,
        source_kind=item.source_kind,
        is_pension_related=item.is_pension_related,
        rejection_reason=redact_text(item.rejection_reason),
        urls=[sanitize_url(u) for u in item.urls],
        warning_flags=flags,
        source_excerpt_masked=redact_text(item.source_excerpt),
    )
