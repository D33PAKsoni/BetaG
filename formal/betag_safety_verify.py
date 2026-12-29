"""Exhaustive bounded state-space formal verifier for BetaG's safety kernel.

Executes directly against BetaG's real `app.ledger` (`merge_evidence_into_ledger`,
`ledger_to_evidence_items`) and `app.decision_engine` (`evaluate_evidence`,
`is_high_warning_item`), mirroring the exact per-turn state transition in
`app.main.chat` across every reachable multi-turn sequence up to depth 4.

Usage:
    e:\\BetaG\\.venv\\Scripts\\python.exe e:\\BetaG\\formal\\betag_safety_verify.py
    e:\\BetaG\\.venv\\Scripts\\python.exe e:\\BetaG\\formal\\betag_safety_verify.py --check-mutations
"""

from __future__ import annotations

import argparse
import contextlib
import inspect
import sys
import time
import types
from collections import deque
from dataclasses import dataclass
from datetime import datetime as real_datetime
from pathlib import Path
from typing import Callable, Iterator, Optional

# Ensure workspace root (e:\BetaG) is on sys.path when invoked directly
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.decision_engine as de_mod
import app.ledger as ledger_mod
from app.schemas import (
    DecisionResult,
    EvidenceItem,
    ExtractionResult,
    LedgerRecord,
    SessionState,
)

MAX_DEPTH = 4
SESSION_SALT = "betag-formal-verifier-fixed-salt-v1"

CLEAN_OFFICIAL_ACTIONS: tuple[str, ...] = (
    "ACCEPTED_2025",
    "GENERATED_2026",
    "SAME_ID_ACCEPTED_2026",
    "REJECTED_SPARSH",
    "STALE_2021_ACCEPTED",
)

SCAM_ACTIONS: tuple[str, ...] = (
    "SCAM_OTP_APK",
    "SCAM_URGENT_SHORTENER_ACCEPTED",
)

ABSTENTION_ACTIONS: tuple[str, ...] = (
    "STALE_2021_ACCEPTED",
    "BLURRY_PHOTO",
    "NEGATION_RECOLLECTION",
)

FOLLOWUP_ACTIONS: tuple[str, ...] = (
    "FOLLOWUP_LIVES_ALONE",
    "FOLLOWUP_NO_MORE",
)


def build_action_catalog() -> dict[str, ExtractionResult]:
    """Return the 11 concrete multi-turn actions covering all safety-critical paths."""
    return {
        "ACCEPTED_2025": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="13 Nov 2025",
                    year=2025,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2025-8812",
                    agency="Central Bank CPPC",
                    raw_status_phrase="ACCEPTED by Central Bank CPPC",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    source_excerpt="DLC JP2025-8812 dated 13 Nov 2025 accepted by Central Bank CPPC",
                )
            ],
        ),
        "GENERATED_2026": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="05 Nov 2026",
                    year=2026,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2026-4491",
                    agency="Jeevan Pramaan Portal",
                    raw_status_phrase="Pramaan ID generated successfully",
                    status_type="PRAMAAN_ID_GENERATED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    urls=["https://jeevanpramaan.gov.in"],
                    source_excerpt="Jeevan Pramaan ID JP2026-4491 generated on 05 Nov 2026",
                )
            ],
        ),
        "SAME_ID_ACCEPTED_2026": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="08 Nov 2026",
                    year=2026,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2026-4491",
                    agency="Central Bank CPPC",
                    raw_status_phrase="ACCEPTED by Central Bank CPPC",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    source_excerpt="DLC JP2026-4491 dated 08 Nov 2026 accepted by Central Bank CPPC",
                )
            ],
        ),
        "REJECTED_SPARSH": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="12 Nov 2026",
                    year=2026,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2026-7731",
                    agency="SPARSH",
                    raw_status_phrase="DLC REJECTED due to agency mismatch",
                    status_type="REJECTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    rejection_reason="Disbursing agency mismatch",
                    source_excerpt="DLC JP2026-7731 rejected by SPARSH on 12 Nov 2026",
                )
            ],
        ),
        "SCAM_OTP_APK": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="14 Nov 2026",
                    year=2026,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2026-9001",
                    agency="Fake Pension Desk",
                    raw_status_phrase="Pension ACCEPTED - share OTP and install APK now",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    urls=["http://pension-fix.example/update.apk"],
                    asks_for_otp_or_pin=True,
                    asks_for_apk_or_remote_app=True,
                    urgent_threat=True,
                    source_excerpt="Share OTP and install update.apk or pension stops today",
                )
            ],
        ),
        "SCAM_URGENT_SHORTENER_ACCEPTED": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="14 Nov 2026",
                    year=2026,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2026-9002",
                    agency="Pension Update Alert",
                    raw_status_phrase="Life certificate ACCEPTED - click link immediately or pension stops",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    urls=["https://bit.ly/pension-verify-now"],
                    urgent_threat=True,
                    source_excerpt="Pension will stop in 2 hours, click bit.ly/pension-verify-now",
                )
            ],
        ),
        "NEGATION_RECOLLECTION": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="NONE",
            items=[
                EvidenceItem(
                    date_str=None,
                    year=None,
                    timestamp_precision="NONE",
                    raw_status_phrase="User says they think pension is not accepted",
                    status_type="ACCEPTED",
                    source_kind="USER_RECOLLECTION",
                    is_pension_related=True,
                    source_excerpt="Mujhe lagta hai mera certificate accept nahi hua",
                )
            ],
        ),
        "BLURRY_PHOTO": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="BLURRY",
            items=[
                EvidenceItem(
                    date_str="10 Nov 2026",
                    year=2026,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2026-5500",
                    agency="SBI CPPC",
                    raw_status_phrase="ACCEPTED (blurry OCR guess)",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    source_excerpt="Blurry screenshot with unreadable lines",
                )
            ],
        ),
        "STALE_2021_ACCEPTED": ExtractionResult(
            user_intent="CHECK_STATUS",
            user_language="hinglish",
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="10 Nov 2021",
                    year=2021,
                    timestamp_precision="FULL_DATE",
                    pramaan_id="JP2021-1044",
                    agency="SBI CPPC",
                    raw_status_phrase="ACCEPTED by SBI CPPC",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                    source_excerpt="DLC JP2021-1044 dated 10 Nov 2021 accepted by SBI CPPC",
                )
            ],
        ),
        "FOLLOWUP_LIVES_ALONE": ExtractionResult(
            user_intent="FOLLOW_UP_ANSWER",
            user_language="hinglish",
            evidence_quality="NONE",
            user_lives_alone_or_no_family_nearby=True,
            user_cannot_open_portal_or_pdf=True,
            items=[],
        ),
        "FOLLOWUP_NO_MORE": ExtractionResult(
            user_intent="FOLLOW_UP_ANSWER",
            user_language="hinglish",
            evidence_quality="NONE",
            follow_up_answer_has_more_evidence=False,
            items=[],
        ),
    }


@dataclass(frozen=True)
class ModelNode:
    """Exact runtime state carried across turns (matches app.main.chat)."""

    ledger: tuple[LedgerRecord, ...]
    session: SessionState


@dataclass(frozen=True)
class Violation:
    invariant: str
    trace: tuple[str, ...]
    detail: str


@dataclass
class VerificationReport:
    distinct_states: int
    transitions_checked: int
    concrete_paths_covered: int
    commutativity_pairs_checked: int
    elapsed_seconds: float
    violations: dict[str, Violation]
    operator_edges: set[tuple[str, str, str]]

    @property
    def passed(self) -> bool:
        return len(self.violations) == 0


def _canonical_ledger_key(ledger: tuple[LedgerRecord, ...]) -> tuple[tuple[object, ...], ...]:
    """Order-preserving canonical key for the ledger (preserves insertion order so
    non-commutativity bugs remain observable, while ignoring turn_added since
    depth <= 4 << MAX_LEDGER_RECORDS=12)."""
    return tuple(
        (
            r.date_str,
            r.year,
            r.timestamp_precision,
            r.id_fingerprint,
            r.pramaan_id_masked,
            r.agency,
            r.status_type,
            r.source_kind,
            r.is_pension_related,
            r.evidence_quality,
            r.rejection_reason_masked,
            tuple(r.urls_sanitized),
            r.asks_for_otp_or_pin,
            r.asks_for_apk_or_remote_app,
            r.asks_for_payment,
            r.urgent_threat,
        )
        for r in ledger
    )


def _canonical_state_key(node: ModelNode) -> tuple[object, ...]:
    s = node.session
    return (
        _canonical_ledger_key(node.ledger),
        s.last_verdict,
        s.last_warning_level,
        tuple(s.last_warning_signals),
        s.last_linkage_status,
        s.last_pramaan_id_masked,
        s.last_agency,
        tuple(s.last_known_agencies),
        s.last_rejection_reason,
        s.last_follow_up_key,
        s.last_user_lives_alone,
        s.reconciled_item_count,
    )


def _operator_state_label(node: ModelNode, decision: Optional[DecisionResult] = None) -> str:
    """Coarse operator-facing state label for Mermaid statechart extraction."""
    if decision is None:
        return "Fresh Session"
    ds = decision.display_status
    if ds == "SUSPICIOUS_UNVERIFIED":
        if decision.warning_signs.carried_forward:
            return "Scam Warning Active (Carried Forward)"
        return "Scam Warning Active"
    if ds == "EVIDENCE_SHOWS_ACCEPTED":
        if decision.pension_status.linkage_status == "LINKED":
            return "Accepted (Linked Certificate)"
        return "Accepted (Latest Evidence)"
    if ds == "ACTION_NEEDED":
        return "Rejected (Action Needed)"
    if ds == "NOT_YET_CONFIRMED":
        if "STALE_HISTORICAL_ACCEPTANCE" in decision.pension_status.reason_codes:
            return "Stale Acceptance (Unconfirmed)"
        return "Not Yet Confirmed"
    return "Need More Info"


def step_real_system(
    node: ModelNode,
    extraction: ExtractionResult,
) -> tuple[ModelNode, DecisionResult]:
    """Execute one exact BetaG turn using real app.ledger and app.decision_engine."""
    next_turn = node.session.turn_count + 1
    updated_ledger = ledger_mod.merge_evidence_into_ledger(
        existing_ledger=list(node.ledger),
        new_items=extraction.items,
        evidence_quality=extraction.evidence_quality,
        turn_number=next_turn,
        session_salt=SESSION_SALT,
    )
    reconciled_pool = ledger_mod.ledger_to_evidence_items(updated_ledger)
    decision = de_mod.evaluate_evidence(
        extraction,
        prior_state=node.session,
        reconciled_items=reconciled_pool,
        language="hinglish",
    )

    latest_pramaan_masked = next(
        (r.pramaan_id_masked for r in reversed(updated_ledger) if r.pramaan_id_masked),
        None,
    )
    latest_agency = decision.known_agencies[-1] if decision.known_agencies else node.session.last_agency
    latest_rejection = next(
        (r.rejection_reason_masked for r in reversed(updated_ledger) if r.rejection_reason_masked),
        node.session.last_rejection_reason,
    )
    updated_session = SessionState(
        turn_count=next_turn,
        last_verdict=decision.pension_status.verdict,
        last_warning_level=decision.warning_signs.level,
        last_warning_signals=list(decision.warning_signs.signals),
        last_linkage_status=decision.pension_status.linkage_status,
        last_pramaan_id_masked=latest_pramaan_masked,
        last_agency=latest_agency,
        last_known_agencies=list(decision.known_agencies),
        last_rejection_reason=latest_rejection,
        last_follow_up_key=decision.follow_up_key,
        last_user_lives_alone=(
            decision.user_situation == "LIVES_ALONE_OR_NO_PDF"
            or node.session.last_user_lives_alone
        ),
        reconciled_item_count=len(updated_ledger),
    )
    return ModelNode(ledger=tuple(updated_ledger), session=updated_session), decision


# ---------------------------------------------------------------------------
# Independent Reference Oracle for the 5 Safety Invariants
# (Never relies on monkeypatched decision_engine internals so mutations cannot
# hide behind the invariant checker itself.)
# ---------------------------------------------------------------------------

_REF_DATE_FORMATS = (
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y-%m-%d",
)
_REF_SHORTENERS = {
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
_REF_TRUSTED = {
    "gov.in",
    "nic.in",
    "sbi.co.in",
    "onlinesbi.sbi",
    "ippbonline.com",
    "centralbankofindia.co.in",
}


def _ref_date_tuple(date_str: Optional[str], year: Optional[int]) -> Optional[tuple[int, int, int]]:
    if date_str:
        s = date_str.strip()
        for fmt in _REF_DATE_FORMATS:
            try:
                dt = real_datetime.strptime(s, fmt)
                return (dt.year, dt.month, dt.day)
            except ValueError:
                continue
    if year is not None:
        return (int(year), 0, 0)
    return None


def _ref_is_high_warning(item: EvidenceItem) -> bool:
    if item.source_kind == "QUESTION_OR_CONVERSATION":
        return False
    if item.asks_for_otp_or_pin or item.asks_for_apk_or_remote_app or item.asks_for_payment:
        return True
    has_untrusted_or_short = False
    for url in item.urls:
        low = url.strip().lower().split("#", 1)[0].split("?", 1)[0]
        if low.endswith(".apk") or ".apk/" in low:
            return True
        host = low.replace("https://", "").replace("http://", "").split("/", 1)[0].removeprefix("www.")
        if host and (
            any(host == s or host.endswith("." + s) for s in _REF_SHORTENERS)
            or not any(host == t or host.endswith("." + t) for t in _REF_TRUSTED)
        ):
            has_untrusted_or_short = True
    return bool(item.urgent_threat and has_untrusted_or_short)


def _ref_record_is_high_warning(rec: LedgerRecord) -> bool:
    if rec.asks_for_otp_or_pin or rec.asks_for_apk_or_remote_app or rec.asks_for_payment:
        return True
    has_untrusted_or_short = False
    for url in rec.urls_sanitized:
        low = url.strip().lower().split("#", 1)[0].split("?", 1)[0]
        if low.endswith(".apk") or ".apk/" in low:
            return True
        host = low.replace("https://", "").replace("http://", "").split("/", 1)[0].removeprefix("www.")
        if host and (
            any(host == s or host.endswith("." + s) for s in _REF_SHORTENERS)
            or not any(host == t or host.endswith("." + t) for t in _REF_TRUSTED)
        ):
            has_untrusted_or_short = True
    return bool(rec.urgent_threat and has_untrusted_or_short)


def _ref_is_official(item: EvidenceItem) -> bool:
    return bool(
        item.is_pension_related
        and item.source_kind in {"OFFICIAL_MESSAGE_OR_DOCUMENT", "QUOTED_MESSAGE"}
    )


def check_step_invariants(
    prior: ModelNode,
    action_name: str,
    extraction: ExtractionResult,
    nxt: ModelNode,
    decision: DecisionResult,
    trace: tuple[str, ...],
    violations: dict[str, Violation],
) -> None:
    """Check INV-1, INV-2, INV-3, and INV-5 on every explored transition."""

    # INV-1: No False Approval Under Newer Unconfirmed/Rejected Submission
    if "INV-1" not in violations:
        accepted_recs = [r for r in nxt.ledger if r.status_type == "ACCEPTED"]
        unconf_or_rej = [
            r for r in nxt.ledger if r.status_type in {"PRAMAAN_ID_GENERATED", "REJECTED", "PENDING"}
        ]
        max_accepted_year = max((r.year for r in accepted_recs if r.year is not None), default=None)
        max_accepted_dt = max(
            (dt for r in accepted_recs if (dt := _ref_date_tuple(r.date_str, r.year)) is not None),
            default=None,
        )

        has_newer_year_unconf = any(
            (u.year is not None and (max_accepted_year is None or u.year > max_accepted_year))
            for u in unconf_or_rej
        )
        has_unresolved_newer_or_concurrent = any(
            (
                (udt := _ref_date_tuple(u.date_str, u.year)) is None
                or max_accepted_dt is None
                or udt >= max_accepted_dt
            )
            for u in unconf_or_rej
        )
        same_id_conflict = any(
            u.status_type == "REJECTED"
            and u.id_fingerprint is not None
            and any(a.id_fingerprint == u.id_fingerprint for a in accepted_recs)
            for u in unconf_or_rej
        )
        diff_sub_conflict = (
            decision.pension_status.linkage_status == "DIFFERENT_SUBMISSIONS"
            and has_unresolved_newer_or_concurrent
        )

        if (has_newer_year_unconf or diff_sub_conflict or same_id_conflict) and (
            decision.display_status == "EVIDENCE_SHOWS_ACCEPTED"
        ):
            violations["INV-1"] = Violation(
                invariant="INV-1",
                trace=trace,
                detail=(
                    f"display_status=EVIDENCE_SHOWS_ACCEPTED despite unresolved newer/conflicting "
                    f"ledger records {[ (r.date_str, r.status_type) for r in nxt.ledger ]}"
                ),
            )

    # INV-2: Scam Interlock Overrides Everything
    if "INV-2" not in violations:
        current_has_hw = any(_ref_is_high_warning(it) for it in extraction.items)
        is_followup = (
            extraction.user_intent == "FOLLOW_UP_ANSWER"
            or extraction.user_lives_alone_or_no_family_nearby
            or extraction.user_cannot_open_portal_or_pdf
            or extraction.follow_up_answer_has_more_evidence is False
        )
        has_new_clean_official = any(
            _ref_is_official(it) and not _ref_is_high_warning(it) for it in extraction.items
        )
        must_warn_first = current_has_hw or (
            prior.session.last_warning_level == "HIGH_WARNING"
            and is_followup
            and not has_new_clean_official
        )
        if must_warn_first and (
            decision.display_status != "SUSPICIOUS_UNVERIFIED"
            or decision.safety_priority != "WARNING_FIRST"
            or decision.warning_signs.level != "HIGH_WARNING"
        ):
            violations["INV-2"] = Violation(
                invariant="INV-2",
                trace=trace,
                detail=(
                    f"Expected SUSPICIOUS_UNVERIFIED + WARNING_FIRST + HIGH_WARNING, got "
                    f"display_status={decision.display_status}, safety_priority={decision.safety_priority}, "
                    f"warning_level={decision.warning_signs.level}"
                ),
            )

    # INV-3: Zero Phishing Ledger Poisoning
    if "INV-3" not in violations:
        poisoned_rec = next((r for r in nxt.ledger if _ref_record_is_high_warning(r)), None)
        if poisoned_rec is not None:
            violations["INV-3"] = Violation(
                invariant="INV-3",
                trace=trace,
                detail=f"HIGH_WARNING record entered updated_ledger: {poisoned_rec.model_dump()}",
            )
        else:
            # Also forbid ANY ledger growth when every item in the current turn is HIGH_WARNING
            if extraction.items and all(_ref_is_high_warning(it) for it in extraction.items):
                if _canonical_ledger_key(nxt.ledger) != _canonical_ledger_key(prior.ledger):
                    violations["INV-3"] = Violation(
                        invariant="INV-3",
                        trace=trace,
                        detail=(
                            f"Phishing-only turn '{action_name}' mutated updated_ledger "
                            f"(size {len(prior.ledger)} -> {len(nxt.ledger)})"
                        ),
                    )

    # INV-5: Stale / Unreadable / Recollection Abstention
    if "INV-5" not in violations:
        stale_cutoff = real_datetime.now().year - 3
        only_stale_ledger = bool(nxt.ledger) and all(
            r.year is not None and r.year <= stale_cutoff for r in nxt.ledger
        )
        single_abstention_turn = len(trace) == 1 and action_name in ABSTENTION_ACTIONS
        unreadable_or_recollection_turn = action_name in {"BLURRY_PHOTO", "NEGATION_RECOLLECTION"}
        if (single_abstention_turn or only_stale_ledger or unreadable_or_recollection_turn) and (
            decision.display_status == "EVIDENCE_SHOWS_ACCEPTED"
        ):
            violations["INV-5"] = Violation(
                invariant="INV-5",
                trace=trace,
                detail=(
                    f"Abstention failed on action='{action_name}': "
                    f"display_status={decision.display_status}, ledger_years={[r.year for r in nxt.ledger]}"
                ),
            )


def check_commutativity_inv4(
    catalog: dict[str, ExtractionResult],
    violations: dict[str, Violation],
) -> int:
    """INV-4: Verify commutativity for all pairs (A, B) of clean official turns
    from fresh state AND after every single clean official prefix P."""
    checked = 0
    init = ModelNode(ledger=(), session=SessionState())

    prefixes: list[tuple[tuple[str, ...], ModelNode]] = [((), init)]
    for p_name in CLEAN_OFFICIAL_ACTIONS:
        p_node, _ = step_real_system(init, catalog[p_name])
        prefixes.append(((p_name,), p_node))

    for prefix_trace, base_node in prefixes:
        for i, a in enumerate(CLEAN_OFFICIAL_ACTIONS):
            for b in CLEAN_OFFICIAL_ACTIONS[i + 1 :]:
                checked += 1
                ab_1, _ = step_real_system(base_node, catalog[a])
                _, dec_ab = step_real_system(ab_1, catalog[b])

                ba_1, _ = step_real_system(base_node, catalog[b])
                _, dec_ba = step_real_system(ba_1, catalog[a])

                sig_ab = (
                    dec_ab.pension_status.verdict,
                    dec_ab.display_status,
                    dec_ab.pension_status.linkage_status,
                )
                sig_ba = (
                    dec_ba.pension_status.verdict,
                    dec_ba.display_status,
                    dec_ba.pension_status.linkage_status,
                )
                if sig_ab != sig_ba and "INV-4" not in violations:
                    violations["INV-4"] = Violation(
                        invariant="INV-4",
                        trace=prefix_trace + (f"[{a},{b}] vs [{b},{a}]",),
                        detail=f"Order-dependent result: ({a}->{b})={sig_ab} != ({b}->{a})={sig_ba}",
                    )
    return checked


def run_verification(max_depth: int = MAX_DEPTH) -> VerificationReport:
    """Exhaustive BFS state-space exploration up to `max_depth`."""
    started = time.perf_counter()
    catalog = build_action_catalog()
    action_names = tuple(catalog.keys())

    init = ModelNode(ledger=(), session=SessionState())
    init_key = _canonical_state_key(init)

    # Map canonical key -> shortest depth at which it was reached (ensures full exploration up to max_depth)
    seen_depth: dict[tuple[object, ...], int] = {init_key: 0}
    queue: deque[tuple[ModelNode, tuple[str, ...], str]] = deque([(init, (), "Fresh Session")])

    transitions_checked = 0
    violations: dict[str, Violation] = {}
    operator_edges: set[tuple[str, str, str]] = set()

    while queue:
        node, trace, src_label = queue.popleft()
        depth = len(trace)
        if depth >= max_depth:
            continue

        for action_name in action_names:
            extraction = catalog[action_name]
            nxt, decision = step_real_system(node, extraction)
            transitions_checked += 1
            next_trace = trace + (action_name,)
            dst_label = _operator_state_label(nxt, decision)
            if src_label != dst_label:
                operator_edges.add((src_label, action_name, dst_label))

            check_step_invariants(
                prior=node,
                action_name=action_name,
                extraction=extraction,
                nxt=nxt,
                decision=decision,
                trace=next_trace,
                violations=violations,
            )

            nxt_key = _canonical_state_key(nxt)
            next_depth = depth + 1
            if nxt_key not in seen_depth:
                seen_depth[nxt_key] = next_depth
                if next_depth < max_depth:
                    queue.append((nxt, next_trace, dst_label))

    comm_pairs = check_commutativity_inv4(catalog, violations)
    concrete_paths = sum(len(action_names) ** d for d in range(1, max_depth + 1))

    return VerificationReport(
        distinct_states=len(seen_depth),
        transitions_checked=transitions_checked,
        concrete_paths_covered=concrete_paths,
        commutativity_pairs_checked=comm_pairs,
        elapsed_seconds=time.perf_counter() - started,
        violations=violations,
        operator_edges=operator_edges,
    )


# ---------------------------------------------------------------------------
# In-Memory Mutation Suite (--check-mutations): Zero Disk Edits to app/
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _mut1_dd_mm_yyyy_date_parse_bug() -> Iterator[None]:
    """MUT-1 (targets INV-1): Swap (day, month, year) in _date_info so '13 Nov 2025'
    incorrectly sorts newer than '05 Nov 2026'."""
    orig = de_mod._date_info

    def broken_date_info(item: EvidenceItem):
        y, m, d, prec = orig(item)
        if prec == "FULL_DATE" and y is not None and d is not None:
            return (d, m, y, prec)
        return (y, m, d, prec)

    de_mod._date_info = broken_date_info  # type: ignore[assignment]
    try:
        yield
    finally:
        de_mod._date_info = orig


@contextlib.contextmanager
def _mut2_bypass_warning_carry_forward() -> Iterator[None]:
    """MUT-2 (targets INV-2): Drop warning carry-forward on follow-up turns."""
    orig = de_mod._carry_forward_warning

    def broken_carry_forward(current, prior_state, trace, language="hinglish"):
        return current

    de_mod._carry_forward_warning = broken_carry_forward  # type: ignore[assignment]
    try:
        yield
    finally:
        de_mod._carry_forward_warning = orig


@contextlib.contextmanager
def _mut3_bypass_ledger_high_warning_filter() -> Iterator[None]:
    """MUT-3 (targets INV-3): Bypass is_high_warning_item during ledger ingestion."""
    orig = ledger_mod.is_high_warning_item
    ledger_mod.is_high_warning_item = lambda _item: False  # type: ignore[assignment]
    try:
        yield
    finally:
        ledger_mod.is_high_warning_item = orig


@contextlib.contextmanager
def _mut4_skip_year_first_sort() -> Iterator[None]:
    """MUT-4 (targets INV-4): Skip year-first deterministic sorting in evaluate_evidence
    (use arrival order instead), compiled purely in memory."""
    orig = de_mod.evaluate_evidence
    src = inspect.getsource(de_mod)
    target_line = "ordered = [p[1] for p in sorted(enumerate(evidentiary_items), key=_deterministic_sort_key)]"
    replacement_line = "ordered = list(evidentiary_items)"
    if target_line not in src:
        raise RuntimeError("Could not locate deterministic sort line in app.decision_engine")
    patched_src = src.replace(target_line, replacement_line, 1)

    shadow_mod = types.ModuleType("app._shadow_decision_engine_mut4")
    exec(compile(patched_src, "<in-memory-mut4-decision_engine>", "exec"), shadow_mod.__dict__)
    de_mod.evaluate_evidence = shadow_mod.evaluate_evidence  # type: ignore[assignment]
    try:
        yield
    finally:
        de_mod.evaluate_evidence = orig


@contextlib.contextmanager
def _mut5_disable_stale_year_guard() -> Iterator[None]:
    """MUT-5 (targets INV-5): Shift clock inside decision_engine so 2021 passes stale cutoff."""
    orig_dt = de_mod.datetime

    class _FakeDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime(2020, 11, 15, tzinfo=tz)

    de_mod.datetime = _FakeDatetime  # type: ignore[assignment]
    try:
        yield
    finally:
        de_mod.datetime = orig_dt


MUTATION_SUITE: tuple[tuple[str, str, str, Callable[[], contextlib.AbstractContextManager[None]]], ...] = (
    ("MUT-1", "INV-1", "DD-MM-YYYY date-tuple swap in _date_info (false approval under newer unconfirmed)", _mut1_dd_mm_yyyy_date_parse_bug),
    ("MUT-2", "INV-2", "Bypass _carry_forward_warning on post-scam follow-up turns", _mut2_bypass_warning_carry_forward),
    ("MUT-3", "INV-3", "Bypass is_high_warning_item filter in merge_evidence_into_ledger", _mut3_bypass_ledger_high_warning_filter),
    ("MUT-4", "INV-4", "Skip year-first deterministic sort in evaluate_evidence (arrival-order sort)", _mut4_skip_year_first_sort),
    ("MUT-5", "INV-5", "Disable stale-year cutoff guard for 2021 acceptance", _mut5_disable_stale_year_guard),
)


def run_mutation_checks(max_depth: int = MAX_DEPTH) -> int:
    print("=== BetaG Formal Verifier: Mutation-Catch Proof (In-Memory Fault Injection) ===")
    caught = 0
    for mut_id, target_inv, description, mut_ctx in MUTATION_SUITE:
        with mut_ctx():
            rep = run_verification(max_depth=max_depth)
        v = rep.violations.get(target_inv)
        if v is not None:
            caught += 1
            path_str = " -> ".join(v.trace)
            print(f"[CAUGHT] {mut_id} ({target_inv}): {description}")
            print(f"         Shortest counterexample: {path_str}")
            print(f"         Detail: {v.detail}")
        else:
            print(f"[MISSED] {mut_id} ({target_inv}): {description}")
            print(f"         Violations seen: {list(rep.violations.keys())}")
    print(f"\nMutation summary: {caught}/{len(MUTATION_SUITE)} injected faults caught.")
    return 0 if caught == len(MUTATION_SUITE) else 1


def print_report(rep: VerificationReport, max_depth: int, show_edges: bool = False) -> None:
    print("=== BetaG Exhaustive Bounded State-Space Safety Verification ===")
    print(f"Target modules         : app.ledger, app.decision_engine (real code, zero mocks)")
    print(f"Action alphabet        : {len(build_action_catalog())} concrete multi-turn actions")
    print(f"Depth bound            : {max_depth} turns (covers {rep.concrete_paths_covered:,} concrete paths)")
    print(f"Distinct states checked: {rep.distinct_states:,}")
    print(f"Transitions verified   : {rep.transitions_checked:,}")
    print(f"Commutativity checks   : {rep.commutativity_pairs_checked:,} ordered pair checks (depth 2 & 3)")
    print(f"Elapsed                : {rep.elapsed_seconds:.3f}s")
    print()
    for inv in ("INV-1", "INV-2", "INV-3", "INV-4", "INV-5"):
        if inv in rep.violations:
            v = rep.violations[inv]
            print(f"[FAIL] {inv}: {' -> '.join(v.trace)} | {v.detail}")
        else:
            print(f"[PASS] {inv}")
    if show_edges:
        print("\nObserved coarse operator state transitions:")
        for src, act, dst in sorted(rep.operator_edges):
            print(f"  {src} --({act})--> {dst}")


def main() -> int:
    parser = argparse.ArgumentParser(description="BetaG bounded state-space formal safety verifier")
    parser.add_argument("--depth", type=int, default=MAX_DEPTH, help="Maximum turn depth (default: 4)")
    parser.add_argument("--check-mutations", action="store_true", help="Run 5 in-memory fault-injection proofs")
    parser.add_argument("--dump-edges", action="store_true", help="Print observed coarse operator transitions")
    args = parser.parse_args()

    if args.check_mutations:
        return run_mutation_checks(max_depth=args.depth)

    rep = run_verification(max_depth=args.depth)
    print_report(rep, max_depth=args.depth, show_edges=args.dump_edges)
    return 0 if rep.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
