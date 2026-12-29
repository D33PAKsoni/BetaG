"""Regression tests for all 10 edge cases identified before Slice 2.

Written BEFORE fixing app/ so we can confirm failures on Slice 1 and verify
every root cause is resolved afterward.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.decision_engine import evaluate_evidence
from app.gemini_extractor import extract_evidence
from app.main import app
from app.pii_masker import mask_evidence_item, redact_text
from app.response_builder import build_response
from app.schemas import EvidenceItem, ExtractionResult, SessionState

client = TestClient(app)


def test_reg1_negation_not_accepted_never_approves() -> None:
    ext = extract_evidence("My current DLC was not accepted.", "en")
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict != "EVIDENCE_SHOWS_ACCEPTED"
    # A user's spoken/typed statement without an official SMS should request evidence
    assert dec.pension_status.verdict == "NEED_MORE_INFO"


def test_reg2_question_was_my_dlc_accepted_is_not_evidence() -> None:
    ext = extract_evidence("Was my DLC accepted?", "en")
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "NEED_MORE_INFO"
    assert "USER_STATEMENT_NOT_VERIFIED_EVIDENCE" in dec.pension_status.reason_codes or not ext.items


def test_reg3_non_pension_loan_approved_never_approves_pension() -> None:
    ext = extract_evidence("Your loan was approved.", "en")
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "NEED_MORE_INFO"
    assert dec.pension_status.verdict != "EVIDENCE_SHOWS_ACCEPTED"


def test_reg4_advisory_never_share_otp_is_not_scam_warning() -> None:
    ext = extract_evidence("Never share your OTP.", "en")
    dec = evaluate_evidence(ext)
    assert dec.warning_signs.level == "NONE"
    assert dec.pension_status.verdict == "NEED_MORE_INFO"


def test_reg5_full_date_2025_accepted_vs_year_only_2026_generated() -> None:
    ext = ExtractionResult(
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="13 November 2025",
                year=2025,
                pramaan_id="JP2025-1111",
                status_type="ACCEPTED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                raw_status_phrase="Accepted",
            ),
            EvidenceItem(
                date_str=None,
                year=2026,
                pramaan_id="JP2026-2222",
                status_type="PRAMAAN_ID_GENERATED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                raw_status_phrase="Pramaan ID generated",
            ),
        ],
    )
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert dec.pension_status.linkage_status == "DIFFERENT_SUBMISSIONS"
    assert "PREVIOUS_ACCEPTED_NOT_CURRENT" in dec.pension_status.reason_codes


def test_reg5b_three_submissions_multi_year_checks_all_items() -> None:
    ext = ExtractionResult(
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(date_str="05 Nov 2023", year=2023, pramaan_id="JP2023-1001", status_type="ACCEPTED", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
            EvidenceItem(date_str="10 Nov 2024", year=2024, pramaan_id="JP2024-1002", status_type="ACCEPTED", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
            EvidenceItem(year=2025, pramaan_id="JP2025-1003", status_type="PRAMAAN_ID_GENERATED", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
        ],
    )
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert dec.pension_status.linkage_status == "DIFFERENT_SUBMISSIONS"


def test_reg5c_same_year_full_date_vs_year_only_is_ambiguous() -> None:
    ext = ExtractionResult(
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(date_str="13 November 2025", year=2025, pramaan_id="JP2025-1111", status_type="ACCEPTED", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
            EvidenceItem(date_str=None, year=2025, pramaan_id="JP2025-2222", status_type="PRAMAAN_ID_GENERATED", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
        ],
    )
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "NOT_YET_CONFIRMED"


def test_reg6_same_pramaan_id_opposite_final_decisions_no_timestamps() -> None:
    ext = ExtractionResult(
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(pramaan_id="JP2025-5555", status_type="REJECTED", raw_status_phrase="Rejected", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
            EvidenceItem(pramaan_id="JP2025-5555", status_type="ACCEPTED", raw_status_phrase="Accepted", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
        ],
    )
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert "CONFLICTING_FINAL_DECISIONS" in dec.pension_status.reason_codes


def test_reg6b_same_pramaan_id_pending_to_accepted_with_clear_dates_allowed() -> None:
    ext = ExtractionResult(
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(date_str="02 Nov 2025", year=2025, pramaan_id="JP2025-6104", status_type="PENDING", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
            EvidenceItem(date_str="05 Nov 2025", year=2025, pramaan_id="JP2025-6104", status_type="ACCEPTED", source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True),
        ],
    )
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict == "EVIDENCE_SHOWS_ACCEPTED"
    assert dec.pension_status.linkage_status == "LINKED"


def test_reg7_partial_screenshot_containing_accepted_refuses_approval() -> None:
    ext = ExtractionResult(
        evidence_quality="PARTIAL",
        items=[EvidenceItem(status_type="ACCEPTED", raw_status_phrase="Accepted")],
    )
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict != "EVIDENCE_SHOWS_ACCEPTED"
    assert dec.pension_status.verdict == "NEED_MORE_INFO"


def test_reg8_suspicious_rejection_prioritizes_safety_and_preserves_warning_on_followup() -> None:
    r1 = client.post(
        "/api/chat",
        data={
            "message": "Kya yeh message sahi hai?",
            "language": "hinglish",
            "sample_id": "pension_scam_warning",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["decision"]["pension_status"]["verdict"] == "ACTION_NEEDED"
    assert d1["decision"]["warning_signs"]["level"] == "HIGH_WARNING"
    assert d1["decision"]["safety_priority"] == "WARNING_FIRST"
    # Must NOT instruct user to resubmit a new Pramaan ID based solely on the suspicious SMS
    combined1 = (d1["assistant_message"] + " " + (d1["next_step"] or "")).lower()
    assert "naya pramaan id" not in combined1
    assert "submit a new" not in combined1
    assert "fresh certificate" not in combined1

    # Turn 2 follow-up: warning must persist!
    r2 = client.post(
        "/api/chat",
        data={
            "message": "Nahi beta, bas yahi message aaya hai.",
            "language": "hinglish",
            "session_state": json.dumps(d1["session_state"]),
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["decision"]["warning_signs"]["level"] == "HIGH_WARNING"
    assert d2["decision"]["warning_signs"]["signals"]
    assert d2["decision"]["safety_priority"] == "WARNING_FIRST"
    combined2 = (d2["assistant_message"] + " " + (d2["next_step"] or "")).lower()
    assert "naya pramaan id" not in combined2
    assert "submit a new" not in combined2


def test_reg9_meera_lives_alone_cannot_open_pdf_keeps_context_and_gives_office_route() -> None:
    r1 = client.post(
        "/api/chat",
        data={"message": "Beta, mera Jeevan Pramaan ho gaya kya?", "language": "hinglish"},
    )
    assert r1.status_code == 200
    s1 = r1.json()["session_state"]

    r2 = client.post(
        "/api/chat",
        data={
            "message": "Yeh mera SMS screenshot hai.",
            "language": "hinglish",
            "sample_id": "meera_mixed_history",
            "session_state": json.dumps(s1),
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    s2 = d2["session_state"]

    # Hindi/Hinglish living-alone reply
    r3 = client.post(
        "/api/chat",
        data={
            "message": "Nahi beta, main akeli rehti hoon. Mujhe PDF kholna nahi aata.",
            "language": "hinglish",
            "session_state": json.dumps(s2),
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert d3["decision"]["user_situation"] == "LIVES_ALONE_OR_NO_PDF"
    assert "photo bhejein" not in d3["assistant_message"].lower()
    assert d3["handoff"] is not None
    assert d3["handoff"]["office_spoken_script"]
    assert d3["handoff"]["trusted_person_message"]
    assert d3["handoff"]["agency_guidance"]
    # Ensure handoff never leaks raw Pramaan IDs, OTPs, or URLs
    handoff_dump = json.dumps(d3["handoff"])
    assert "JP2025-4491" not in handoff_dump
    assert "JP2024-8812" not in handoff_dump
    assert "http://" not in handoff_dump
    assert "https://" not in handoff_dump

    # English variant
    r3_en = client.post(
        "/api/chat",
        data={
            "message": "I live alone and cannot open the PDF.",
            "language": "en",
            "session_state": json.dumps(s2),
        },
    )
    assert r3_en.status_code == 200
    d3_en = r3_en.json()
    assert d3_en["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert d3_en["decision"]["user_situation"] == "LIVES_ALONE_OR_NO_PDF"
    assert d3_en["handoff"] is not None


def test_reg10_otp_and_sensitive_url_query_params_redacted_everywhere() -> None:
    raw = "Your OTP is 482910. Visit https://bank.example/status?ppo=DEL998877&aadhaar=123456789012&token=secret123"
    redacted = redact_text(raw) or ""
    assert "482910" not in redacted
    assert "DEL998877" not in redacted
    assert "123456789012" not in redacted
    assert "secret123" not in redacted
    assert "[OTP-REDACTED]" in redacted

    item = EvidenceItem(
        status_type="UNKNOWN",
        asks_for_otp_or_pin=True,
        urls=["https://bank.example/status?ppo=DEL998877&aadhaar=123456789012&token=secret123#frag"],
        source_excerpt=raw,
    )
    masked = mask_evidence_item(item)
    masked_dump = json.dumps(masked.model_dump())
    for forbidden in ("482910", "DEL998877", "123456789012", "secret123", "frag"):
        assert forbidden not in masked_dump

    r = client.post(
        "/api/chat",
        data={"message": raw, "language": "en"},
    )
    assert r.status_code == 200
    resp_dump = json.dumps(r.json())
    for forbidden in ("482910", "DEL998877", "123456789012", "secret123"):
        assert forbidden not in resp_dump
