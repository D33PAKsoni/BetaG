"""Held-out fictional scenarios NOT used to tune prompts or demo presets."""

from __future__ import annotations

from app.decision_engine import evaluate_evidence
from app.schemas import EvidenceItem, ExtractionResult


def _off(**kw: object) -> EvidenceItem:
    return EvidenceItem(source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True, **kw)  # type: ignore[arg-type]


def test_heldout_sampann_telecom_rejection() -> None:
    ext = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="18 Nov 2025",
                year=2025,
                pramaan_id="JP2025-3302",
                agency="SAMPANN DoT",
                status_type="REJECTED",
                rejection_reason="Legacy bank selected instead of SAMPANN CCA office",
            )
        ],
    )
    decision = evaluate_evidence(ext)
    assert decision.pension_status.verdict == "ACTION_NEEDED"
    assert decision.warning_signs.level == "NONE"


def test_heldout_same_pramaan_id_progresses_to_accepted() -> None:
    ext = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="02 Nov 2025",
                year=2025,
                pramaan_id="JP2025-6104",
                agency="Jeevan Pramaan Portal",
                status_type="PRAMAAN_ID_GENERATED",
            ),
            _off(
                date_str="05 Nov 2025",
                year=2025,
                pramaan_id="JP2025-6104",
                agency="PNB CPPC",
                status_type="ACCEPTED",
            ),
        ],
    )
    decision = evaluate_evidence(ext)
    assert decision.pension_status.verdict == "EVIDENCE_SHOWS_ACCEPTED"
    assert decision.pension_status.linkage_status == "LINKED"
    assert decision.warning_signs.level == "NONE"


def test_heldout_blurry_partial_crop_refuses_approval() -> None:
    ext = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="BLURRY",
        items=[_off(status_type="ACCEPTED", raw_status_phrase="...cepted...")],
    )
    decision = evaluate_evidence(ext)
    assert decision.pension_status.verdict == "NEED_MORE_INFO"
    assert decision.follow_up_key == "ask_for_clearer_photo"


def test_heldout_2023_accepted_vs_2025_pending() -> None:
    ext = ExtractionResult(
        user_intent="CHECK_STATUS",
        user_language="hinglish",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="10 Nov 2023",
                year=2023,
                pramaan_id="JP2023-1122",
                agency="Bank of Baroda",
                status_type="ACCEPTED",
            ),
            _off(
                date_str="15 Nov 2025",
                year=2025,
                pramaan_id="JP2025-9901",
                agency="Bank of Baroda CPPC",
                status_type="PENDING",
            ),
        ],
    )
    decision = evaluate_evidence(ext)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.pension_status.linkage_status == "DIFFERENT_SUBMISSIONS"


def test_heldout_polite_phishing_fee_demand() -> None:
    ext = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="16 Nov 2025",
                year=2025,
                status_type="PENDING",
                raw_status_phrase="Verification pending",
                urls=["https://dlc-verify-helper.example/pay"],
                asks_for_payment=True,
                urgent_threat=False,
            )
        ],
    )
    decision = evaluate_evidence(ext)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.warning_signs.level == "HIGH_WARNING"


def test_heldout_legitimate_ippb_doorstep_receipt() -> None:
    ext = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="07 Nov 2025",
                year=2025,
                pramaan_id="JP2025-7070",
                agency="IPPB",
                status_type="PRAMAAN_ID_GENERATED",
                raw_status_phrase="DLC generated via doorstep postman (Rs 70 fee receipt)",
                urls=["https://www.ippbonline.com/web/ippb/digital-life-certificate"],
                asks_for_payment=False,
            )
        ],
    )
    decision = evaluate_evidence(ext)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.warning_signs.level == "NONE"


def test_heldout_zero_false_approvals_summary() -> None:
    non_accepted_cases = [
        ExtractionResult(
            evidence_quality="CLEAR",
            same_submission_uncertain=True,
            items=[
                _off(status_type="ACCEPTED", raw_status_phrase="Accepted"),
                _off(status_type="PRAMAAN_ID_GENERATED", raw_status_phrase="Generated"),
            ],
        ),
        ExtractionResult(evidence_quality="BLURRY", items=[_off(status_type="ACCEPTED")]),
        ExtractionResult(
            evidence_quality="CLEAR",
            items=[
                _off(date_str="01 Nov 2024", year=2024, pramaan_id="JP2024-1111", status_type="ACCEPTED"),
                _off(date_str="01 Nov 2025", year=2025, pramaan_id="JP2025-2222", status_type="PRAMAAN_ID_GENERATED"),
            ],
        ),
        ExtractionResult(evidence_quality="CLEAR", items=[_off(date_str="05 Nov 2025", year=2025, status_type="REJECTED")]),
        ExtractionResult(evidence_quality="CLEAR", items=[_off(status_type="PENDING")]),
    ]
    false_approvals = sum(
        1
        for case in non_accepted_cases
        if evaluate_evidence(case).pension_status.verdict == "EVIDENCE_SHOWS_ACCEPTED"
    )
    assert false_approvals == 0
