"""Unit tests for BetaG's deterministic decision engine and PII masker."""

from __future__ import annotations

from app.decision_engine import evaluate_evidence
from app.pii_masker import mask_identifier, redact_text
from app.schemas import EvidenceItem, ExtractionResult, SessionState


def _off(**kw: object) -> EvidenceItem:
    return EvidenceItem(source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True, **kw)  # type: ignore[arg-type]


def test_current_generation_vs_previous_acceptance_never_falsely_approves() -> None:
    extraction = ExtractionResult(
        user_intent="CHECK_STATUS",
        user_language="hinglish",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="12 Nov 2024",
                year=2024,
                pramaan_id="JP2024-8812",
                agency="Central Bank CPPC",
                raw_status_phrase="ACCEPTED by Central Bank CPPC",
                status_type="ACCEPTED",
            ),
            _off(
                date_str="08 Nov 2025",
                year=2025,
                pramaan_id="JP2025-4491",
                agency="Jeevan Pramaan Portal",
                raw_status_phrase="Jeevan Pramaan ID generated successfully",
                status_type="PRAMAAN_ID_GENERATED",
                urls=["https://jeevanpramaan.gov.in"],
            ),
        ],
    )
    decision = evaluate_evidence(extraction)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.pension_status.linkage_status == "DIFFERENT_SUBMISSIONS"
    assert "PREVIOUS_ACCEPTED_NOT_CURRENT" in decision.pension_status.reason_codes
    assert decision.warning_signs.level == "NONE"
    assert decision.needs_clarification is True


def test_unlinked_ambiguous_accepted_and_generated_asks_clarification() -> None:
    extraction = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        same_submission_uncertain=False,
        items=[
            _off(status_type="ACCEPTED", raw_status_phrase="Life certificate accepted"),
            _off(status_type="PRAMAAN_ID_GENERATED", raw_status_phrase="Pramaan ID generated"),
        ],
    )
    decision = evaluate_evidence(extraction)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.pension_status.linkage_status == "UNLINKED_UNCERTAIN"
    assert decision.needs_clarification is True
    assert decision.follow_up_key == "clarify_which_submission"


def test_status_and_warning_signs_are_independent_findings() -> None:
    extraction = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="12 Nov 2025",
                year=2025,
                status_type="REJECTED",
                raw_status_phrase="DLC is REJECTED",
                urls=["http://bit.ly/dlc-fix-now"],
                asks_for_otp_or_pin=True,
                asks_for_apk_or_remote_app=True,
                urgent_threat=True,
            )
        ],
    )
    decision = evaluate_evidence(extraction)
    assert decision.pension_status.verdict == "ACTION_NEEDED"
    assert decision.warning_signs.level == "HIGH_WARNING"
    assert any("OTP" in s for s in decision.warning_signs.signals)
    assert any("APK" in s for s in decision.warning_signs.signals)


def test_legitimate_non_gov_bank_url_alone_does_not_trigger_warning() -> None:
    extraction = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="14 Nov 2025",
                year=2025,
                pramaan_id="JP2025-5511",
                agency="SBI",
                status_type="ACCEPTED",
                raw_status_phrase="Accepted by SBI CPPC",
                urls=["https://sbi.co.in/pension-status"],
            )
        ],
    )
    decision = evaluate_evidence(extraction)
    assert decision.pension_status.verdict == "EVIDENCE_SHOWS_ACCEPTED"
    assert decision.warning_signs.level == "NONE"


def test_unfamiliar_non_gov_url_alone_without_high_risk_cues_does_not_warn() -> None:
    extraction = ExtractionResult(
        user_intent="CHECK_STATUS",
        evidence_quality="CLEAR",
        items=[
            _off(
                date_str="14 Nov 2025",
                year=2025,
                pramaan_id="JP2025-9999",
                agency="State Pension Portal",
                status_type="PRAMAAN_ID_GENERATED",
                urls=["https://pension-help-example.org/info"],
            )
        ],
    )
    decision = evaluate_evidence(extraction)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.warning_signs.level == "NONE"


def test_follow_up_answer_with_no_more_evidence_preserves_not_yet_confirmed() -> None:
    prior = SessionState(
        turn_count=2,
        reconciled_item_count=1,
        last_verdict="NOT_YET_CONFIRMED",
        last_linkage_status="DIFFERENT_SUBMISSIONS",
        last_pramaan_id_masked="XXXX4491",
        last_follow_up_key="ask_for_new_certificate_or_bank_sms",
    )
    follow_up = ExtractionResult(
        user_intent="FOLLOW_UP_ANSWER",
        evidence_quality="NONE",
        follow_up_answer_has_more_evidence=False,
        items=[],
    )
    decision = evaluate_evidence(follow_up, prior_state=prior)
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert decision.follow_up_key == "give_concrete_next_step"
    assert decision.needs_clarification is False


def test_pii_masking_hides_ids_and_keeps_dates() -> None:
    assert mask_identifier("JP2025-4491") == "XXXX4491"
    raw = "On 08 Nov 2025, Aadhaar 1234 5678 9012, PPO DEL/2020/987654, JP2025-4491, call 9876543210."
    masked = redact_text(raw)
    assert masked is not None
    assert "08 Nov 2025" in masked
    assert "1234 5678 9012" not in masked
    assert "XXXX-XXXX-9012" in masked
    assert "9876543210" not in masked
    assert "XXXXXX3210" in masked
    assert "JP2025-4491" not in masked
    assert "XXXX4491" in masked
