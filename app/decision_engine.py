"""Deterministic safety & multi-turn evidence reconciliation engine for BetaG.

Pure Python — ZERO LLM calls. Guarantees:
1. Pension status and suspicious warning signs are ALWAYS evaluated separately;
   visible `display_status` becomes `SUSPICIOUS_UNVERIFIED` whenever HIGH_WARNING fires
   so a green Accepted badge can NEVER appear alongside a scam warning.
2. Conservative defaults: missing `evidence_quality` ('NONE'), unknown `source_kind`,
   or `is_pension_related=False` can NEVER produce EVIDENCE_SHOWS_ACCEPTED.
3. Full multi-turn reconciliation: evaluates the COMPLETE ledger across turns so
   (2026 generated -> 2025 accepted) and (2025 accepted -> 2026 generated) produce
   the exact same verdict and ordered timeline.
4. Same-date opposite/mixed statuses without timestamps are order-independent ->
   NOT_YET_CONFIRMED (CHRONOLOGY_AMBIGUOUS).
5. Living-alone / accessibility needs shape HOW we help, never the underlying verdict.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from app.pii_masker import assert_safe_for_sharing, mask_identifier, redact_text
from app.schemas import (
    DecisionResult,
    DisplayStatusType,
    EvidenceItem,
    ExtractionResult,
    LanguageCode,
    LinkageStatus,
    PensionStatusFinding,
    SafetyPriority,
    SessionState,
    TimelineEntry,
    TimestampPrecision,
    UserSituation,
    WarningSignsFinding,
)

CONFIDENCE_NOTE = (
    "Based only on the messages you shared. BetaG does not directly access "
    "your bank, SPARSH, or government records."
)

WARNING_DISCLAIMERS: dict[LanguageCode, str] = {
    "hi": (
        "BetaG केवल सामान्य चेतावनी के संकेत दिखाता है। यह किसी मैसेज के असली "
        "होने की पुष्टि या धोखाधड़ी से सुरक्षा की गारंटी नहीं दे सकता।"
    ),
    "hinglish": (
        "BetaG sirf aam warning signs dikhata hai. Yeh kisi message ko asli "
        "saabit ya fraud se poori suraksha ki guarantee nahi de sakta."
    ),
    "en": (
        "BetaG highlights common warning signs only. It cannot definitively "
        "authenticate a message or guarantee protection from fraud."
    ),
}

WARNING_DISCLAIMER = WARNING_DISCLAIMERS["en"]

_WARNING_TEXT: dict[LanguageCode, dict[str, str]] = {
    "hi": {
        "otp": "OTP, PIN या पासवर्ड माँगा जा रहा है",
        "apk": "APK या रिमोट-एक्सेस ऐप इंस्टॉल करने को कह रहा है",
        "payment": "पेंशन बचाने या जाँच के नाम पर ऑनलाइन पैसे माँगे जा रहे हैं",
        "apk_url": "सीधे APK फ़ाइल का लिंक दिया गया है ({domain})",
        "urgent_link": "तुरंत पेंशन बंद करने की धमकी के साथ छोटा या अनजान लिंक है",
        "urgent_only": "तुरंत पेंशन बंद होने की डराने वाली भाषा है",
        "shortener_only": "इसमें छोटा (shortened) लिंक है जिसका असली पता छुपा है",
    },
    "hinglish": {
        "otp": "OTP, PIN ya password maang raha hai",
        "apk": "APK ya remote-access app install karne ko keh raha hai",
        "payment": "Pension bachane ya verify karne ke naam par online paise maange ja rahe hain",
        "apk_url": "Seedhe APK file ka link diya gaya hai ({domain})",
        "urgent_link": "Urgent pension-stoppage dhamki ke saath shortened ya unfamiliar link hai",
        "urgent_only": "Urgent ya darane wali pension-stoppage bhasha hai",
        "shortener_only": "Shortened link hai jiska asli address chhupa hai",
    },
    "en": {
        "otp": "Asks for OTP, PIN, or password",
        "apk": "Asks to install an APK or remote-access app",
        "payment": "Demands an online fee or payment to verify/save pension",
        "apk_url": "Links directly to an APK file ({domain})",
        "urgent_link": "Combines urgent pension-stoppage threat with a shortened or unfamiliar link",
        "urgent_only": "Uses urgent or threatening language about pension stoppage",
        "shortener_only": "Contains a shortened link whose destination is hidden",
    },
}

SHORTENER_DOMAINS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "rb.gy",
    "goo.gl",
    "is.gd",
    "cutt.ly",
    "shorturl.at",
    "ow.ly",
}

TRUSTED_DOMAINS = {
    "gov.in",
    "nic.in",
    "sbi.co.in",
    "onlinesbi.sbi",
    "ippbonline.com",
    "centralbankofindia.co.in",
    "pnbindia.in",
    "bankofbaroda.in",
    "hdfcbank.com",
    "icicibank.com",
    "axisbank.com",
    "canarabank.com",
    "unionbankofindia.co.in",
    "indianbank.in",
    "bankofindia.co.in",
}

_DATE_FORMATS = (
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y-%m-%d",
    "%b %d, %Y",
    "%B %d, %Y",
)

_YEAR_RE = re.compile(r"\b(20\d{2})\b")

_PORTAL_ONLY_LABELS = {
    "jeevan pramaan portal",
    "jeevan pramaan",
    "dlc portal",
}


def _extract_domain(url: str) -> str:
    candidate = url.strip()
    if not candidate:
        return ""
    if not re.match(r"^https?://", candidate, re.IGNORECASE):
        candidate = "http://" + candidate
    try:
        parsed = urlparse(candidate)
        return (parsed.hostname or "").lower().removeprefix("www.")
    except Exception:
        return ""


def _is_trusted_domain(domain: str) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in TRUSTED_DOMAINS)


def _is_shortener(domain: str) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in SHORTENER_DOMAINS)


def _date_info(item: EvidenceItem) -> tuple[Optional[int], Optional[int], Optional[int], TimestampPrecision]:
    """Return (year, month, day, precision) with year independent of precision."""
    if item.date_str:
        raw = item.date_str.strip()
        cleaned = re.sub(r"\s+", " ", raw.replace(",", " "))
        for fmt in _DATE_FORMATS:
            for s in (raw, cleaned):
                try:
                    dt = datetime.strptime(s, fmt)
                    return (dt.year, dt.month, dt.day, "FULL_DATE")
                except ValueError:
                    continue
        m = _YEAR_RE.search(raw)
        if m:
            return (int(m.group(1)), None, None, "YEAR_ONLY")
    if item.year:
        return (int(item.year), None, None, "YEAR_ONLY")
    return (None, None, None, "NONE")


def _sort_key_year_first(pair: tuple[int, EvidenceItem]) -> tuple[int, int, int, int, int]:
    """Sort dated items by (has_year, year, month, day, original_index).

    Crucially, year is compared BEFORE precision/month/day so a 2026 year-only
    item ALWAYS sorts AFTER a 13 November 2025 full-date item.
    """
    idx, item = pair
    y, m, d, _ = _date_info(item)
    return (1 if y is not None else 0, y or 0, m or 0, d or 0, idx)


def _normalize_id(val: Optional[str]) -> Optional[str]:
    if not val:
        return None
    if val.startswith("FP_"):
        return val
    norm = re.sub(r"[^A-Z0-9]", "", val.upper())
    return norm or None


def _summarize_item(item: EvidenceItem, masked_override: Optional[str] = None) -> str:
    parts: list[str] = []
    if item.date_str:
        parts.append(item.date_str)
    elif item.year:
        parts.append(f"{item.year} (year only)")
    mid = masked_override if masked_override is not None else (
        mask_identifier(item.pramaan_id) if item.pramaan_id and not item.pramaan_id.startswith("FP_") else None
    )
    if mid:
        parts.append(f"ID {mid}")
    status_label = {
        "ACCEPTED": "Accepted",
        "PRAMAAN_ID_GENERATED": "Pramaan ID generated (approval unconfirmed)",
        "REJECTED": "Rejected",
        "PENDING": "Pending",
        "UNKNOWN": "Status unclear",
    }.get(item.status_type, "Status unclear")
    parts.append(status_label)
    if item.agency:
        parts.append(f"({redact_text(item.agency)})")
    return " · ".join(parts)


def _collect_known_agencies(items: list[EvidenceItem], prior_state: Optional[SessionState]) -> list[str]:
    agencies: list[str] = []
    for it in items:
        if it.agency:
            clean = assert_safe_for_sharing(it.agency, strip_urls=True)
            if clean and clean.strip().lower() not in _PORTAL_ONLY_LABELS:
                agencies.append(clean.strip())
    if not agencies and prior_state and prior_state.last_known_agencies:
        agencies.extend(assert_safe_for_sharing(a, strip_urls=True) for a in prior_state.last_known_agencies if a)
    return list(dict.fromkeys(a for a in agencies if a))


def _compare_item_order(a: EvidenceItem, b: EvidenceItem) -> Optional[int]:
    """Return -1 if a < b, 1 if a > b, or None if order cannot be strictly established.

    Same calendar date WITHOUT time-of-day timestamps returns None so order of
    arrival never flips the verdict.
    """
    ya, ma, da, pa = _date_info(a)
    yb, mb, db, pb = _date_info(b)
    if ya is None or yb is None:
        return None
    if ya != yb:
        return -1 if ya < yb else 1
    if pa != "FULL_DATE" or pb != "FULL_DATE":
        return None
    ta = (ya, ma or 0, da or 0)
    tb = (yb, mb or 0, db or 0)
    if ta == tb:
        return None  # Same calendar day without timestamps -> ambiguous order!
    return -1 if ta < tb else 1


def _has_same_year_precision_ambiguity(items: list[EvidenceItem]) -> bool:
    by_year: dict[int, list[TimestampPrecision]] = {}
    for it in items:
        y, _, _, prec = _date_info(it)
        if y is not None:
            by_year.setdefault(y, []).append(prec)
    for precs in by_year.values():
        if len(precs) >= 2 and "YEAR_ONLY" in precs:
            return True
    return False


def _is_official_pension_evidence(item: EvidenceItem) -> bool:
    return bool(
        item.is_pension_related
        and item.source_kind in {"OFFICIAL_MESSAGE_OR_DOCUMENT", "QUOTED_MESSAGE"}
    )


def _is_apk_url(url: str) -> bool:
    candidate = url.strip()
    if not candidate:
        return False
    if not re.match(r"^https?://", candidate, re.IGNORECASE):
        candidate = "http://" + candidate
    try:
        parsed = urlparse(candidate)
        path_low = (parsed.path or "").lower()
        return path_low.endswith(".apk") or ".apk/" in path_low
    except Exception:
        low = candidate.lower().split("#", 1)[0].split("?", 1)[0]
        return low.endswith(".apk")


def is_high_warning_item(item: EvidenceItem) -> bool:
    """Return True if a single EvidenceItem triggers HIGH_WARNING fraud signals.

    Shared by ledger ingestion and timeline rendering so phishing messages
    (including urgent_threat + shortener/unfamiliar URL or .apk URLs) can NEVER
    enter the authoritative multi-turn ledger.
    """
    if item.source_kind == "QUESTION_OR_CONVERSATION":
        return False
    if item.asks_for_otp_or_pin or item.asks_for_apk_or_remote_app or item.asks_for_payment:
        return True
    has_shortener = False
    has_unfamiliar = False
    for url in item.urls:
        if _is_apk_url(url):
            return True
        domain = _extract_domain(url)
        if domain and _is_shortener(domain):
            has_shortener = True
        elif domain and not _is_trusted_domain(domain):
            has_unfamiliar = True
    return bool(item.urgent_threat and (has_shortener or has_unfamiliar))


def evaluate_warning_signs(
    items: list[EvidenceItem],
    language: LanguageCode = "hinglish",
) -> WarningSignsFinding:
    """Evaluate suspicious message warning signs independently of pension status."""
    wt = _WARNING_TEXT[language]
    disc = WARNING_DISCLAIMERS[language]
    high_signals: list[str] = []
    caution_signals: list[str] = []

    for item in items:
        if item.source_kind == "QUESTION_OR_CONVERSATION":
            continue
        if item.asks_for_otp_or_pin:
            high_signals.append(wt["otp"])
        if item.asks_for_apk_or_remote_app:
            high_signals.append(wt["apk"])
        if item.asks_for_payment:
            high_signals.append(wt["payment"])

        has_shortener = False
        has_apk_url = False
        has_unfamiliar_url = False
        for url in item.urls:
            domain = _extract_domain(url)
            if _is_apk_url(url):
                has_apk_url = True
                high_signals.append(wt["apk_url"].format(domain=domain or "unknown link"))
            elif domain and _is_shortener(domain):
                has_shortener = True
            elif domain and not _is_trusted_domain(domain):
                has_unfamiliar_url = True

        if item.urgent_threat and (has_shortener or has_unfamiliar_url or has_apk_url):
            high_signals.append(wt["urgent_link"])
        elif item.urgent_threat:
            caution_signals.append(wt["urgent_only"])

        if has_shortener and not item.urgent_threat:
            caution_signals.append(wt["shortener_only"])

    high_signals = list(dict.fromkeys(high_signals))
    caution_signals = list(dict.fromkeys(caution_signals))

    if high_signals:
        return WarningSignsFinding(
            level="HIGH_WARNING",
            signals=high_signals + caution_signals,
            disclaimer=disc,
        )
    if caution_signals:
        return WarningSignsFinding(
            level="CAUTION",
            signals=caution_signals,
            disclaimer=disc,
        )
    return WarningSignsFinding(level="NONE", signals=[], disclaimer=disc)


def _compute_display_status(verdict: str, safety_priority: SafetyPriority) -> DisplayStatusType:
    if safety_priority == "WARNING_FIRST":
        return "SUSPICIOUS_UNVERIFIED"
    return verdict  # type: ignore[return-value]


def _build_timeline(
    ordered: list[EvidenceItem],
    masked_id_map: dict[int, Optional[str]],
    linkage: LinkageStatus,
    language: LanguageCode,
) -> list[TimelineEntry]:
    """Generate a simple, factual timeline from >=2 reconciled official items."""
    if len(ordered) < 2:
        return []

    date_missing_lbl = {
        "hi": "तारीख नहीं दिखी",
        "hinglish": "Date nahi dikhi",
        "en": "Date not shown",
    }[language]
    year_only_fmt = {
        "hi": "{y} (केवल साल)",
        "hinglish": "{y} (sirf saal)",
        "en": "{y} (year only)",
    }[language]
    status_labels = {
        "hi": {
            "ACCEPTED": "स्वीकार (Accepted)",
            "PRAMAAN_ID_GENERATED": "केवल Pramaan ID बनी",
            "REJECTED": "रिजेक्ट (Rejected)",
            "PENDING": "प्रक्रिया में (Pending)",
            "UNKNOWN": "स्थिति अस्पष्ट",
        },
        "hinglish": {
            "ACCEPTED": "Accepted",
            "PRAMAAN_ID_GENERATED": "Pramaan ID generated",
            "REJECTED": "Rejected",
            "PENDING": "Pending",
            "UNKNOWN": "Status unclear",
        },
        "en": {
            "ACCEPTED": "Accepted",
            "PRAMAAN_ID_GENERATED": "Pramaan ID generated",
            "REJECTED": "Rejected",
            "PENDING": "Pending",
            "UNKNOWN": "Status unclear",
        },
    }[language]
    role_prev = {"hi": "पिछला सर्टिफिकेट", "hinglish": "Pichhla certificate", "en": "Previous certificate"}[language]
    role_new = {"hi": "नया सर्टिफिकेट", "hinglish": "Naya certificate", "en": "Newer certificate"}[language]
    role_same = {"hi": "एक ही सर्टिफिकेट", "hinglish": "Ek hi certificate", "en": "Same certificate"}[language]
    role_msg = {"hi": "मैसेज", "hinglish": "Message", "en": "Message"}[language]

    # Only assign Previous / Newer role labels when strict ordering between oldest & newest is known
    strict_order_known = _compare_item_order(ordered[0], ordered[-1]) == -1

    entries: list[TimelineEntry] = []
    for idx, it in enumerate(ordered):
        y, _, _, prec = _date_info(it)
        if it.date_str and prec == "FULL_DATE":
            date_label = it.date_str
        elif y is not None:
            date_label = year_only_fmt.format(y=y)
        else:
            date_label = date_missing_lbl

        if linkage == "LINKED":
            role_label = role_same
        elif strict_order_known and idx == len(ordered) - 1:
            role_label = role_new
        elif strict_order_known and idx < len(ordered) - 1:
            role_label = role_prev
        else:
            role_label = role_msg

        tone = {
            "ACCEPTED": "accepted",
            "PRAMAAN_ID_GENERATED": "unconfirmed",
            "PENDING": "unconfirmed",
            "REJECTED": "rejected",
            "UNKNOWN": "unclear",
        }.get(it.status_type, "unclear")

        snippet = None
        if it.source_excerpt and not is_high_warning_item(it):
            safe_snip = assert_safe_for_sharing(it.source_excerpt, strip_urls=True)
            if safe_snip and "[query-redacted]" not in safe_snip and "[OTP-REDACTED]" not in safe_snip:
                snippet = safe_snip[:84] + ("…" if len(safe_snip) > 84 else "")

        mid = masked_id_map.get(id(it))
        if mid is None and it.pramaan_id and not it.pramaan_id.startswith("FP_"):
            mid = mask_identifier(it.pramaan_id)

        entries.append(
            TimelineEntry(
                date_label=date_label,
                role_label=role_label,
                status_label=status_labels.get(it.status_type, status_labels["UNKNOWN"]),
                tone=tone,  # type: ignore[arg-type]
                agency=redact_text(it.agency) if it.agency and it.agency.strip().lower() not in _PORTAL_ONLY_LABELS else None,
                pramaan_id_masked=mid,
                excerpt_snippet=snippet,
            )
        )
    return entries


def _with_safety_priority(warning_signs: WarningSignsFinding, trace: list[str]) -> SafetyPriority:
    if warning_signs.level == "HIGH_WARNING":
        trace.append(
            "HIGH_WARNING_PRIORITY: User-facing badge & guidance prioritize fraud safety over unverified message claims."
        )
        return "WARNING_FIRST"
    return "NORMAL"


def _carry_forward_warning(
    current: WarningSignsFinding,
    prior_state: Optional[SessionState],
    trace: list[str],
    language: LanguageCode = "hinglish",
) -> WarningSignsFinding:
    if current.level == "NONE" and prior_state and prior_state.last_warning_level != "NONE":
        trace.append(
            f"WARNING_CARRIED_FORWARD: Preserving prior warning level '{prior_state.last_warning_level}'."
        )
        return WarningSignsFinding(
            level=prior_state.last_warning_level,
            signals=list(prior_state.last_warning_signals),
            carried_forward=True,
            disclaimer=WARNING_DISCLAIMERS[language],
        )
    return current


def evaluate_evidence(
    extraction: ExtractionResult,
    prior_state: Optional[SessionState] = None,
    reconciled_items: Optional[list[tuple[EvidenceItem, Optional[str]]]] = None,
    language: LanguageCode = "hinglish",
) -> DecisionResult:
    """Evaluate pension status & warning signs deterministically across reconciled evidence.

    When `reconciled_items` is supplied (from the HMAC-signed multi-turn ledger), it
    supersedes single-turn item inspection for status/timeline evaluation while
    current-turn `extraction.items` still drives warning-sign detection cleanly.
    """
    trace: list[str] = []
    reason_codes: list[str] = []
    warning_signs = evaluate_warning_signs(extraction.items, language=language)

    current_official = [it for it in extraction.items if _is_official_pension_evidence(it)]
    non_pension_items = [
        it for it in extraction.items if (not it.is_pension_related and it.source_kind == "NON_PENSION_MESSAGE")
    ]
    user_statement_items = [
        it for it in extraction.items if it.source_kind in {"USER_RECOLLECTION", "QUESTION_OR_CONVERSATION"}
    ]

    # Suspicious items in current turn MUST trigger WARNING_FIRST immediately and must NOT be
    # silently overridden by an older clean ledger.
    current_has_high_warning = warning_signs.level == "HIGH_WARNING"

    # Also never silently resurrect a prior clean ledger when the current turn is:
    # - a follow-up right after a HIGH_WARNING turn (must carry forward warning instead!)
    # - a blurry/partial photo, non-pension message, or user negation/recollection with no new official evidence.
    prior_was_high_warning = bool(prior_state and prior_state.last_warning_level == "HIGH_WARNING")
    current_turn_blocks_prior_ledger = (
        not current_official
        and (
            prior_was_high_warning
            or extraction.evidence_quality in {"BLURRY", "PARTIAL"}
            or extraction.non_pension_topic_detected
            or bool(non_pension_items)
            or bool(user_statement_items)
        )
    )

    # Build authoritative evidentiary pool
    masked_id_map: dict[int, Optional[str]] = {}
    if reconciled_items is not None and not current_has_high_warning and not current_turn_blocks_prior_ledger:
        evidentiary_items: list[EvidenceItem] = []
        for item, mid in reconciled_items:
            if _is_official_pension_evidence(item) and not is_high_warning_item(item):
                evidentiary_items.append(item)
                masked_id_map[id(item)] = mid
        if len(evidentiary_items) > len(current_official) and current_official:
            trace.append(
                f"MULTITURN_RECONCILED: Combined {len(evidentiary_items)} verified item(s) across turns."
            )
    else:
        evidentiary_items = current_official

    known_agencies = _collect_known_agencies(evidentiary_items, prior_state)
    user_situation: UserSituation = (
        "LIVES_ALONE_OR_NO_PDF"
        if (extraction.user_lives_alone_or_no_family_nearby or extraction.user_cannot_open_portal_or_pdf)
        else "STANDARD"
    )

    has_established_pramaan_id = any(
        (it.pramaan_id is not None or it.status_type == "PRAMAAN_ID_GENERATED")
        and not (it.asks_for_otp_or_pin or it.asks_for_apk_or_remote_app or it.asks_for_payment)
        for it in evidentiary_items
    )

    # Case 1: Fresh or follow-up turn with NO official pension evidence
    if not evidentiary_items:
        # Only preserve prior verdict when server-verified prior_state has one
        has_verified_prior = bool(prior_state and prior_state.last_verdict and prior_state.reconciled_item_count > 0)
        is_follow_up = bool(
            extraction.user_intent == "FOLLOW_UP_ANSWER"
            or extraction.user_cannot_open_portal_or_pdf
            or extraction.user_lives_alone_or_no_family_nearby
            or extraction.follow_up_answer_has_more_evidence is False
        )
        if has_verified_prior and is_follow_up and prior_state is not None:
            warning_signs = _carry_forward_warning(warning_signs, prior_state, trace, language=language)
            safety_priority = _with_safety_priority(warning_signs, trace)
            verdict = prior_state.last_verdict or "NEED_MORE_INFO"
            trace.append(f"FOLLOW_UP_CONTINUITY: Preserving verified prior verdict '{verdict}'.")
            reason_codes.append("PRIOR_VERDICT_PRESERVED")

            if user_situation == "LIVES_ALONE_OR_NO_PDF":
                reason_codes.append("USER_LIVES_ALONE_OR_NO_PDF")
                if verdict == "EVIDENCE_SHOWS_ACCEPTED":
                    fu_key = "guide_living_alone_accepted"
                elif verdict == "ACTION_NEEDED":
                    fu_key = "guide_living_alone_rejected"
                else:
                    fu_key = "guide_living_alone_unconfirmed"
                needs_clar = False
            elif extraction.follow_up_answer_has_more_evidence is False:
                reason_codes.append("NO_ADDITIONAL_EVIDENCE_AVAILABLE")
                user_situation = "NO_MORE_EVIDENCE"
                fu_key = "give_concrete_next_step"
                needs_clar = False
            else:
                fu_key = prior_state.last_follow_up_key or "ask_for_evidence"
                needs_clar = True

            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    latest_item_summary=(
                        f"Earlier ID {prior_state.last_pramaan_id_masked}"
                        if prior_state.last_pramaan_id_masked
                        else None
                    ),
                    linkage_status=prior_state.last_linkage_status or "SINGLE_OR_NONE",
                    reason_codes=reason_codes,
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=prior_state.reconciled_item_count,
                has_established_pramaan_id=bool(prior_state.last_pramaan_id_masked),
                has_established_rejection=(verdict == "ACTION_NEEDED"),
                needs_clarification=needs_clar,
                follow_up_key=fu_key,
            )

        # Follow-up after a HIGH_WARNING suspicious message (even though it wasn't put in verified ledger)
        if prior_state and prior_state.last_warning_level != "NONE" and is_follow_up:
            warning_signs = _carry_forward_warning(warning_signs, prior_state, trace, language=language)
            safety_priority = _with_safety_priority(warning_signs, trace)
            verdict = prior_state.last_verdict or "NEED_MORE_INFO"
            reason_codes.append("PRIOR_WARNING_PRESERVED")
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=reason_codes,
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=0,
                has_established_pramaan_id=False,
                has_established_rejection=False,
                needs_clarification=False,
                follow_up_key="warning_first_guidance",
            )

        # Fresh chat (NO verified prior evidence)
        safety_priority = _with_safety_priority(warning_signs, trace)
        if user_situation == "LIVES_ALONE_OR_NO_PDF":
            trace.append("FRESH_LIVES_ALONE: No prior message sent; giving general offline/direct-help guidance without inventing evidence.")
            reason_codes.extend(["NO_EVIDENCE_PROVIDED", "USER_LIVES_ALONE_OR_NO_PDF"])
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict="NEED_MORE_INFO",
                    confidence_note=CONFIDENCE_NOTE,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=reason_codes,
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status("NEED_MORE_INFO", safety_priority),
                safety_priority=safety_priority,
                user_situation="LIVES_ALONE_OR_NO_PDF",
                known_agencies=[],
                reconciled_item_count=0,
                has_established_pramaan_id=False,
                has_established_rejection=False,
                needs_clarification=True,
                follow_up_key="guide_living_alone_fresh",
            )

        if extraction.non_pension_topic_detected or (non_pension_items and not user_statement_items):
            trace.append("NON_PENSION_MESSAGE: Not about pension or Jeevan Pramaan.")
            reason_codes.append("NON_PENSION_MESSAGE")
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict="NEED_MORE_INFO",
                    confidence_note=CONFIDENCE_NOTE,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=reason_codes,
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status("NEED_MORE_INFO", safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=[],
                reconciled_item_count=0,
                needs_clarification=True,
                follow_up_key="explain_pension_scope",
            )

        if user_statement_items:
            trace.append("USER_STATEMENT_NOT_EVIDENCE: Questions, negations, or recollections are NOT verified official evidence.")
            reason_codes.append("USER_STATEMENT_NOT_VERIFIED_EVIDENCE")
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict="NEED_MORE_INFO",
                    confidence_note=CONFIDENCE_NOTE,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=reason_codes,
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status("NEED_MORE_INFO", safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=[],
                reconciled_item_count=0,
                needs_clarification=True,
                follow_up_key="ask_for_official_message",
            )

        if extraction.evidence_quality in {"BLURRY", "PARTIAL"}:
            trace.append(f"INCOMPLETE_IMAGE: evidence_quality={extraction.evidence_quality}.")
            reason_codes.append("EVIDENCE_INCOMPLETE_OR_BLURRY")
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict="NEED_MORE_INFO",
                    confidence_note=CONFIDENCE_NOTE,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=reason_codes,
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status("NEED_MORE_INFO", safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=[],
                reconciled_item_count=0,
                needs_clarification=True,
                follow_up_key="ask_for_clearer_photo",
            )

        trace.append("NO_EVIDENCE: No official SMS, screenshot, or certificate details provided.")
        reason_codes.append("NO_EVIDENCE_PROVIDED")
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict="NEED_MORE_INFO",
                confidence_note=CONFIDENCE_NOTE,
                linkage_status="SINGLE_OR_NONE",
                reason_codes=reason_codes,
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status("NEED_MORE_INFO", safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=[],
            reconciled_item_count=0,
            needs_clarification=True,
            follow_up_key="ask_for_evidence",
        )

    # Case 2: Enforce conservative evidence quality check on CURRENT turn!
    # Missing ('NONE'), 'PARTIAL', or 'BLURRY' quality on current evidence cannot produce approval.
    safety_priority = _with_safety_priority(warning_signs, trace)
    current_quality_ok = (
        extraction.evidence_quality == "CLEAR"
        or (
            not current_official
            and reconciled_items is not None
            and extraction.evidence_quality not in {"BLURRY", "PARTIAL"}
        )
    )
    if not current_quality_ok:
        trace.append(
            f"QUALITY_BLOCK: evidence_quality='{extraction.evidence_quality}'; refusing to confirm approval."
        )
        reason_codes.append("EVIDENCE_INCOMPLETE_OR_BLURRY")
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict="NEED_MORE_INFO",
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=_summarize_item(evidentiary_items[-1], masked_id_map.get(id(evidentiary_items[-1]))),
                linkage_status="SINGLE_OR_NONE",
                reason_codes=reason_codes,
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status("NEED_MORE_INFO", safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(evidentiary_items),
            has_established_pramaan_id=has_established_pramaan_id,
            needs_clarification=True,
            follow_up_key="ask_for_clearer_photo",
        )

    # Defense-in-depth: if prompt injection triggered Agent 2 and Agent 2 fell back/disabled,
    # NEVER trust an unverified ACCEPTED draft.
    if (
        "prompt_injection_cue_detected" in extraction.verifier_trigger_reasons
        and extraction.verification_status in {"fallback_single_pass", "disabled"}
        and any(it.status_type == "ACCEPTED" for it in evidentiary_items)
    ):
        trace.append(
            "INJECTION_FALLBACK_BLOCK: Prompt-injection cue detected and Agent 2 could not verify; refusing approval."
        )
        reason_codes.append("UNVERIFIED_INJECTION_FALLBACK")
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict="NOT_YET_CONFIRMED",
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=_summarize_item(evidentiary_items[-1], masked_id_map.get(id(evidentiary_items[-1]))),
                linkage_status="UNLINKED_UNCERTAIN",
                reason_codes=reason_codes,
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status("NOT_YET_CONFIRMED", safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(evidentiary_items),
            has_established_pramaan_id=has_established_pramaan_id,
            needs_clarification=True,
            follow_up_key="ask_for_official_message",
        )

    # If a clean official message arrived after an earlier separate suspicious message, log context without contaminating clean item
    if current_official and warning_signs.level == "NONE" and prior_state and prior_state.last_warning_level != "NONE":
        trace.append(
            f"SEPARATE_PRIOR_WARNING_NOTED: Earlier turn had '{prior_state.last_warning_level}', evaluating this new clean evidence independently."
        )

    # Sort ALL reconciled items deterministically: year FIRST, then month/day, then status-tie-break (never arrival order!)
    def _deterministic_sort_key(pair: tuple[int, EvidenceItem]) -> tuple[int, int, int, int, str]:
        _, item = pair
        y, m, d, _ = _date_info(item)
        # Status rank used strictly as canonical tie-breaker for timeline display stability
        return (1 if y is not None else 0, y or 0, m or 0, d or 0, item.status_type)

    ordered = [p[1] for p in sorted(enumerate(evidentiary_items), key=_deterministic_sort_key)]
    all_have_year = all(_date_info(it)[0] is not None for it in ordered)

    trace.append(
        f"RECONCILED_COUNT: {len(ordered)} official item(s); all_have_year={all_have_year}."
    )

    # Case 3: Single evidentiary item
    if len(ordered) == 1:
        item = ordered[0]
        summary = _summarize_item(item, masked_id_map.get(id(item)))
        if item.status_type == "ACCEPTED":
            item_year, _, _, _ = _date_info(item)
            stale_cutoff = datetime.now().year - 3
            if item_year is not None and item_year <= stale_cutoff:
                trace.append(
                    f"STALE_HISTORICAL_ACCEPTANCE: Message is from {item_year} (older than recent pension cycles); refusing unconditional current approval."
                )
                verdict = "NOT_YET_CONFIRMED"
                return DecisionResult(
                    pension_status=PensionStatusFinding(
                        verdict=verdict,
                        confidence_note=CONFIDENCE_NOTE,
                        latest_item_summary=summary,
                        linkage_status="UNLINKED_UNCERTAIN",
                        reason_codes=["STALE_HISTORICAL_ACCEPTANCE"],
                        rule_trace=trace,
                    ),
                    warning_signs=warning_signs,
                    display_status=_compute_display_status(verdict, safety_priority),
                    safety_priority=safety_priority,
                    user_situation=user_situation,
                    known_agencies=known_agencies,
                    reconciled_item_count=1,
                    has_established_pramaan_id=has_established_pramaan_id,
                    needs_clarification=True,
                    follow_up_key="clarify_which_submission",
                )
            if extraction.same_submission_uncertain:
                verdict = "NOT_YET_CONFIRMED"
                return DecisionResult(
                    pension_status=PensionStatusFinding(
                        verdict=verdict,
                        confidence_note=CONFIDENCE_NOTE,
                        latest_item_summary=summary,
                        linkage_status="UNLINKED_UNCERTAIN",
                        reason_codes=["SUBMISSION_UNCERTAIN"],
                        rule_trace=trace + ["UNCERTAIN_SUBMISSION: Flagged uncertain."],
                    ),
                    warning_signs=warning_signs,
                    display_status=_compute_display_status(verdict, safety_priority),
                    safety_priority=safety_priority,
                    user_situation=user_situation,
                    known_agencies=known_agencies,
                    reconciled_item_count=1,
                    has_established_pramaan_id=has_established_pramaan_id,
                    needs_clarification=True,
                    follow_up_key="clarify_which_submission",
                )
            trace.append("SINGLE_ACCEPTED: Shared official message reports acceptance.")
            verdict = "EVIDENCE_SHOWS_ACCEPTED"
            fu_key = "guide_living_alone_accepted" if user_situation == "LIVES_ALONE_OR_NO_PDF" else "confirm_nothing_else_pending"
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    latest_item_summary=summary,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=["EVIDENCE_REPORTS_ACCEPTED"],
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=1,
                has_established_pramaan_id=has_established_pramaan_id,
                needs_clarification=False,
                follow_up_key=fu_key,
            )
        if item.status_type == "REJECTED":
            trace.append("SINGLE_REJECTED: Shared message reports rejection.")
            verdict = "ACTION_NEEDED"
            if user_situation == "LIVES_ALONE_OR_NO_PDF":
                fu_key = "guide_living_alone_rejected"
            elif not current_official and extraction.follow_up_answer_has_more_evidence is False:
                fu_key = "give_concrete_next_step"
            else:
                fu_key = "ask_if_agency_details_match"
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    latest_item_summary=summary,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=["SUBMISSION_REJECTED"],
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=1,
                has_established_pramaan_id=has_established_pramaan_id,
                has_established_rejection=(safety_priority != "WARNING_FIRST"),
                needs_clarification=(fu_key == "ask_if_agency_details_match"),
                follow_up_key=fu_key,
            )
        if item.status_type in {"PRAMAAN_ID_GENERATED", "PENDING"}:
            trace.append(f"NOT_FINAL_STATUS: '{item.status_type}' does NOT confirm PDA acceptance.")
            verdict = "NOT_YET_CONFIRMED"
            if user_situation == "LIVES_ALONE_OR_NO_PDF":
                fu_key = "guide_living_alone_unconfirmed"
            elif not current_official and extraction.follow_up_answer_has_more_evidence is False:
                fu_key = "give_concrete_next_step"
            else:
                fu_key = "ask_for_new_certificate_or_bank_sms"
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    latest_item_summary=summary,
                    linkage_status="SINGLE_OR_NONE",
                    reason_codes=[
                        "PRAMAAN_ID_IS_NOT_APPROVAL"
                        if item.status_type == "PRAMAAN_ID_GENERATED"
                        else "STATUS_PENDING"
                    ],
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=1,
                has_established_pramaan_id=has_established_pramaan_id,
                needs_clarification=(fu_key == "ask_for_new_certificate_or_bank_sms"),
                follow_up_key=fu_key,
            )
        verdict = "NEED_MORE_INFO"
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict=verdict,
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=summary,
                linkage_status="SINGLE_OR_NONE",
                reason_codes=["STATUS_UNKNOWN"],
                rule_trace=trace + ["UNKNOWN_STATUS: Status unclear."],
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status(verdict, safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=1,
            has_established_pramaan_id=has_established_pramaan_id,
            needs_clarification=True,
            follow_up_key="ask_for_evidence",
        )

    # Case 4: Multiple reconciled items — bucket by exact ID fingerprint (or normalized raw ID)
    buckets: dict[str, list[EvidenceItem]] = {}
    for it in ordered:
        nid = _normalize_id(it.pramaan_id)
        if nid:
            bkey = f"ID:{nid}"
        else:
            y, _, _, _ = _date_info(it)
            bkey = f"YR:{y}" if y is not None else "UNDATED"
        buckets.setdefault(bkey, []).append(it)

    distinct_ids = {_normalize_id(it.pramaan_id) for it in ordered if _normalize_id(it.pramaan_id)}
    distinct_years = {_date_info(it)[0] for it in ordered if _date_info(it)[0] is not None}

    if len(distinct_ids) >= 2 or len(distinct_years) >= 2:
        linkage: LinkageStatus = "DIFFERENT_SUBMISSIONS"
        trace.append(f"LINKAGE_DIFFERENT: distinct_ids={len(distinct_ids)}, distinct_years={len(distinct_years)}.")
    elif len(distinct_ids) == 1 and all(_normalize_id(it.pramaan_id) for it in ordered):
        linkage = "LINKED"
        trace.append("LINKAGE_MATCH: All items share the exact same ID / fingerprint.")
    else:
        linkage = "UNLINKED_UNCERTAIN"
        trace.append("LINKAGE_UNCERTAIN: Missing or mixed IDs/dates prevent verifying submission identity.")

    timeline = _build_timeline(ordered, masked_id_map, linkage, language)
    latest = ordered[-1]
    previous = ordered[-2]
    latest_summary = _summarize_item(latest, masked_id_map.get(id(latest)))
    previous_summary = _summarize_item(previous, masked_id_map.get(id(previous)))

    # 4a: Opposite final decisions (ACCEPTED vs REJECTED) inside the SAME Pramaan ID bucket
    for bkey, bitems in buckets.items():
        if bkey.startswith("ID:"):
            statuses = {it.status_type for it in bitems}
            if "ACCEPTED" in statuses and "REJECTED" in statuses:
                trace.append("CONFLICTING_FINAL_DECISIONS: Same certificate reports BOTH ACCEPTED and REJECTED.")
                verdict = "NOT_YET_CONFIRMED"
                return DecisionResult(
                    pension_status=PensionStatusFinding(
                        verdict=verdict,
                        confidence_note=CONFIDENCE_NOTE,
                        latest_item_summary=latest_summary,
                        previous_item_summary=previous_summary,
                        linkage_status="LINKED",
                        reason_codes=["CONFLICTING_FINAL_DECISIONS"],
                        rule_trace=trace,
                    ),
                    warning_signs=warning_signs,
                    display_status=_compute_display_status(verdict, safety_priority),
                    safety_priority=safety_priority,
                    user_situation=user_situation,
                    known_agencies=known_agencies,
                    reconciled_item_count=len(ordered),
                    has_established_pramaan_id=has_established_pramaan_id,
                    timeline=timeline,
                    needs_clarification=True,
                    follow_up_key="clarify_conflicting_messages",
                )

    has_any_accepted = any(it.status_type == "ACCEPTED" for it in ordered)
    has_any_rejected = any(it.status_type == "REJECTED" for it in ordered)
    has_any_non_final = any(it.status_type in {"PRAMAAN_ID_GENERATED", "PENDING"} for it in ordered)
    has_earlier_accepted = any(it.status_type == "ACCEPTED" for it in ordered[:-1])

    # 4b: Same-year precision ambiguity (full date vs year-only)
    if _has_same_year_precision_ambiguity(ordered) and has_any_accepted and (has_any_non_final or has_any_rejected):
        trace.append("CHRONOLOGY_AMBIGUOUS: Same year mixes full date and year-only precision.")
        verdict = "NOT_YET_CONFIRMED"
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict=verdict,
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=latest_summary,
                previous_item_summary=previous_summary,
                linkage_status=linkage,
                reason_codes=["CHRONOLOGY_AMBIGUOUS"],
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status(verdict, safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(ordered),
            has_established_pramaan_id=has_established_pramaan_id,
            timeline=timeline,
            needs_clarification=True,
            follow_up_key="clarify_which_submission",
        )

    # 4c: Conflicting statuses with missing dates or uncertainty
    if (
        (extraction.same_submission_uncertain or (linkage == "UNLINKED_UNCERTAIN" and not all_have_year))
        and has_any_accepted
        and (has_any_non_final or has_any_rejected)
    ):
        trace.append("SAFETY_BLOCK: Conflicting statuses without verified linkage/dates -> NOT_YET_CONFIRMED.")
        verdict = "NOT_YET_CONFIRMED"
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict=verdict,
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=latest_summary,
                previous_item_summary=previous_summary,
                linkage_status="UNLINKED_UNCERTAIN",
                reason_codes=["CONFLICTING_UNLINKED_MESSAGES"],
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status(verdict, safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(ordered),
            has_established_pramaan_id=has_established_pramaan_id,
            timeline=timeline,
            needs_clarification=True,
            follow_up_key="clarify_which_submission",
        )

    # 4d: Same-date tie between ACCEPTED and non-ACCEPTED (order-independent!)
    latest_date = _date_info(latest)[:3]
    same_date_items = [it for it in ordered if _date_info(it)[:3] == latest_date and latest_date[0] is not None]
    if len(same_date_items) >= 2:
        sd_statuses = {it.status_type for it in same_date_items}
        if "ACCEPTED" in sd_statuses and (sd_statuses & {"PENDING", "PRAMAAN_ID_GENERATED", "REJECTED"}):
            trace.append("SAME_DATE_AMBIGUOUS: Same calendar date without timestamps -> order-independent NOT_YET_CONFIRMED.")
            verdict = "NOT_YET_CONFIRMED"
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    latest_item_summary=latest_summary,
                    previous_item_summary=previous_summary,
                    linkage_status=linkage,
                    reason_codes=["CHRONOLOGY_AMBIGUOUS"],
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=len(ordered),
                has_established_pramaan_id=has_established_pramaan_id,
                timeline=timeline,
                needs_clarification=True,
                follow_up_key="clarify_which_submission",
            )

    # 4e: Latest is PRAMAAN_ID_GENERATED or PENDING
    if latest.status_type in {"PRAMAAN_ID_GENERATED", "PENDING"}:
        if has_earlier_accepted:
            trace.append("PREVIOUS_ACCEPTED_VS_CURRENT_GENERATED: Earlier acceptance does NOT confirm newer submission.")
            reason_codes.append("PREVIOUS_ACCEPTED_NOT_CURRENT")
        reason_codes.append(
            "PRAMAAN_ID_IS_NOT_APPROVAL"
            if latest.status_type == "PRAMAAN_ID_GENERATED"
            else "STATUS_PENDING"
        )
        verdict = "NOT_YET_CONFIRMED"
        if user_situation == "LIVES_ALONE_OR_NO_PDF":
            fu_key = "guide_living_alone_unconfirmed"
            needs_clar = False
        elif not current_official and extraction.follow_up_answer_has_more_evidence is False:
            fu_key = "give_concrete_next_step"
            needs_clar = False
        else:
            fu_key = "ask_for_new_certificate_or_bank_sms" if linkage == "DIFFERENT_SUBMISSIONS" else "clarify_which_submission"
            needs_clar = True
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict=verdict,
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=latest_summary,
                previous_item_summary=previous_summary,
                linkage_status=linkage,
                reason_codes=reason_codes,
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status(verdict, safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(ordered),
            has_established_pramaan_id=has_established_pramaan_id,
            timeline=timeline,
            needs_clarification=needs_clar,
            follow_up_key=fu_key,
        )

    # 4f: Latest is REJECTED
    if latest.status_type == "REJECTED":
        trace.append("LATEST_REJECTED: Latest message reports rejection.")
        verdict = "ACTION_NEEDED"
        fu_key = "guide_living_alone_rejected" if user_situation == "LIVES_ALONE_OR_NO_PDF" else "ask_if_agency_details_match"
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict=verdict,
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=latest_summary,
                previous_item_summary=previous_summary,
                linkage_status=linkage,
                reason_codes=["SUBMISSION_REJECTED"],
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status(verdict, safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(ordered),
            has_established_pramaan_id=has_established_pramaan_id,
            has_established_rejection=(safety_priority != "WARNING_FIRST"),
            timeline=timeline,
            needs_clarification=True,
            follow_up_key=fu_key,
        )

    # 4g: Latest is ACCEPTED — require STRICT ordering over ALL earlier items!
    if latest.status_type == "ACCEPTED":
        strictly_latest = all(_compare_item_order(earlier, latest) == -1 for earlier in ordered[:-1])
        if linkage in {"LINKED", "DIFFERENT_SUBMISSIONS"} and strictly_latest and not extraction.same_submission_uncertain:
            trace.append(f"{linkage}_ACCEPTED: Strictly newer submission explicitly reports ACCEPTED.")
            verdict = "EVIDENCE_SHOWS_ACCEPTED"
            fu_key = "guide_living_alone_accepted" if user_situation == "LIVES_ALONE_OR_NO_PDF" else "confirm_nothing_else_pending"
            return DecisionResult(
                pension_status=PensionStatusFinding(
                    verdict=verdict,
                    confidence_note=CONFIDENCE_NOTE,
                    latest_item_summary=latest_summary,
                    previous_item_summary=previous_summary,
                    linkage_status=linkage,
                    reason_codes=[
                        "LINKED_SUBMISSION_ACCEPTED" if linkage == "LINKED" else "NEWER_SUBMISSION_ACCEPTED"
                    ],
                    rule_trace=trace,
                ),
                warning_signs=warning_signs,
                display_status=_compute_display_status(verdict, safety_priority),
                safety_priority=safety_priority,
                user_situation=user_situation,
                known_agencies=known_agencies,
                reconciled_item_count=len(ordered),
                has_established_pramaan_id=has_established_pramaan_id,
                timeline=timeline,
                needs_clarification=False,
                follow_up_key=fu_key,
            )

        trace.append("UNLINKED_OR_UNDATED_ACCEPTED_BLOCK: Cannot prove ACCEPTED is strictly latest.")
        verdict = "NOT_YET_CONFIRMED"
        return DecisionResult(
            pension_status=PensionStatusFinding(
                verdict=verdict,
                confidence_note=CONFIDENCE_NOTE,
                latest_item_summary=latest_summary,
                previous_item_summary=previous_summary,
                linkage_status=linkage,
                reason_codes=["UNLINKED_ACCEPTED_UNCERTAIN"],
                rule_trace=trace,
            ),
            warning_signs=warning_signs,
            display_status=_compute_display_status(verdict, safety_priority),
            safety_priority=safety_priority,
            user_situation=user_situation,
            known_agencies=known_agencies,
            reconciled_item_count=len(ordered),
            has_established_pramaan_id=has_established_pramaan_id,
            timeline=timeline,
            needs_clarification=True,
            follow_up_key="clarify_which_submission",
        )

    verdict = "NEED_MORE_INFO"
    return DecisionResult(
        pension_status=PensionStatusFinding(
            verdict=verdict,
            confidence_note=CONFIDENCE_NOTE,
            latest_item_summary=latest_summary,
            previous_item_summary=previous_summary,
            linkage_status=linkage,
            reason_codes=["STATUS_UNKNOWN"],
            rule_trace=trace + ["FALLBACK_UNCLEAR: Could not establish final status."],
        ),
        warning_signs=warning_signs,
        display_status=_compute_display_status(verdict, safety_priority),
        safety_priority=safety_priority,
        user_situation=user_situation,
        known_agencies=known_agencies,
        reconciled_item_count=len(ordered),
        has_established_pramaan_id=has_established_pramaan_id,
        timeline=timeline,
        needs_clarification=True,
        follow_up_key="ask_for_evidence",
    )
