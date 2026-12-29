"""Slice 3 regression tests for multi-turn evidence reconciliation & safety fixes."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.decision_engine import evaluate_evidence
from app.main import app
from app.pii_masker import redact_text
from app.schemas import EvidenceItem, ExtractionResult

client = TestClient(app)


def test_multiturn_2026_generated_then_2025_accepted_matches_reverse() -> None:
    msg_new = "08 Nov 2026: Your Jeevan Pramaan ID JP2026-4491 generated successfully."
    msg_old = "12 Nov 2025: Your DLC JP2025-8812 was accepted by SBI."

    # Sequence A: newer generated first, older accepted second
    a1 = client.post("/api/chat", data={"message": msg_new, "language": "en"}).json()
    a2 = client.post(
        "/api/chat",
        data={"message": msg_old, "language": "en", "session_state": json.dumps(a1["session_state"])},
    ).json()

    # Sequence B: older accepted first, newer generated second
    b1 = client.post("/api/chat", data={"message": msg_old, "language": "en"}).json()
    b2 = client.post(
        "/api/chat",
        data={"message": msg_new, "language": "en", "session_state": json.dumps(b1["session_state"])},
    ).json()

    assert a1["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert a2["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert b1["decision"]["pension_status"]["verdict"] == "EVIDENCE_SHOWS_ACCEPTED"
    assert b2["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"

    assert a2["decision"]["pension_status"]["verdict"] == b2["decision"]["pension_status"]["verdict"]
    assert a2["decision"]["pension_status"]["linkage_status"] == "DIFFERENT_SUBMISSIONS"
    assert b2["decision"]["pension_status"]["linkage_status"] == "DIFFERENT_SUBMISSIONS"

    # Both must produce the same ordered 2-item timeline
    assert len(a2["timeline"]) == 2
    assert len(b2["timeline"]) == 2
    assert "2025" in a2["timeline"][0]["date_label"]
    assert "2026" in a2["timeline"][1]["date_label"]
    assert "2025" in b2["timeline"][0]["date_label"]
    assert "2026" in b2["timeline"][1]["date_label"]


def test_multiturn_duplicate_and_same_last4_distinct_ids() -> None:
    msg1 = "12 Nov 2025: Your DLC JP2025A-4491 was accepted by SBI."
    msg2 = "12 Nov 2025: Your DLC JP2025A-4491 was accepted by SBI."  # exact duplicate
    msg3 = "08 Nov 2026: Your Jeevan Pramaan ID JP2026B-4491 generated successfully."  # SAME last 4!

    r1 = client.post("/api/chat", data={"message": msg1, "language": "en"}).json()
    r2 = client.post("/api/chat", data={"message": msg2, "language": "en", "session_state": json.dumps(r1["session_state"])}).json()
    assert r2["decision"]["reconciled_item_count"] == 1  # deduplicated

    r3 = client.post("/api/chat", data={"message": msg3, "language": "en", "session_state": json.dumps(r2["session_state"])}).json()
    assert r3["decision"]["reconciled_item_count"] == 2
    assert r3["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert r3["decision"]["pension_status"]["linkage_status"] == "DIFFERENT_SUBMISSIONS"


def test_tampered_session_state_and_new_chat_reset() -> None:
    r1 = client.post(
        "/api/chat",
        data={
            "message": "08 Nov 2026: Your Jeevan Pramaan ID JP2026-4491 generated successfully.",
            "language": "en",
        },
    ).json()
    tampered = dict(r1["session_state"])
    tampered["last_verdict"] = "EVIDENCE_SHOWS_ACCEPTED"
    tampered["session_token"] = (tampered.get("session_token") or "") + "tampered"

    # Tampered state must NOT produce forged acceptance!
    r2 = client.post(
        "/api/chat",
        data={"message": "I live alone.", "language": "en", "session_state": json.dumps(tampered)},
    ).json()
    assert r2["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"

    # New chat (empty session_state) clears everything
    r_reset = client.post(
        "/api/chat",
        data={"message": "I live alone and cannot open the PDF.", "language": "en", "session_state": ""},
    ).json()
    assert r_reset["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"
    assert r_reset["decision"]["reconciled_item_count"] == 0


def test_fresh_chat_lives_alone_never_claims_prior_message_or_id() -> None:
    r = client.post(
        "/api/chat",
        data={"message": "I live alone and cannot open the PDF.", "language": "en"},
    ).json()
    assert r["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"
    combined = (r["assistant_message"] + " " + (r["spoken_text"] or "")).lower()
    assert "remember" not in combined
    assert "shared earlier" not in combined
    assert "still not confirmed" not in combined
    if r.get("handoff"):
        ho = (r["handoff"]["office_spoken_script"] + " " + r["handoff"]["trusted_person_message"]).lower()
        assert "received a pramaan id" not in ho
        assert "pramaan id mil gayi" not in ho
        assert "rejected" not in ho


def test_accepted_then_lives_alone_stays_consistent() -> None:
    r1 = client.post(
        "/api/chat",
        data={"message": "12 Nov 2025: Your DLC JP2025-8812 was accepted by SBI.", "language": "en"},
    ).json()
    r2 = client.post(
        "/api/chat",
        data={"message": "I live alone.", "language": "en", "session_state": json.dumps(r1["session_state"])},
    ).json()
    assert r2["decision"]["pension_status"]["verdict"] == "EVIDENCE_SHOWS_ACCEPTED"
    combined = (r2["assistant_message"] + " " + r2["spoken_text"]).lower()
    assert "still not confirmed" not in combined
    assert "accepted" in combined


def test_rejected_then_lives_alone_stays_consistent() -> None:
    r1 = client.post(
        "/api/chat",
        data={"message": "10 Nov 2025: DLC Pramaan ID JP2025-7720 REJECTED by PDA.", "language": "en"},
    ).json()
    r2 = client.post(
        "/api/chat",
        data={"message": "I live alone.", "language": "en", "session_state": json.dumps(r1["session_state"])},
    ).json()
    assert r2["decision"]["pension_status"]["verdict"] == "ACTION_NEEDED"
    combined = (r2["assistant_message"] + " " + r2["spoken_text"]).lower()
    assert "still not confirmed" not in combined
    assert "reject" in combined


def test_same_id_same_date_pending_and_accepted_order_independent() -> None:
    d_pa = evaluate_evidence(
        ExtractionResult(
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="05 Nov 2025",
                    year=2025,
                    pramaan_id="JP2025-1111",
                    status_type="PENDING",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                ),
                EvidenceItem(
                    date_str="05 Nov 2025",
                    year=2025,
                    pramaan_id="JP2025-1111",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                ),
            ],
        )
    )
    d_ap = evaluate_evidence(
        ExtractionResult(
            evidence_quality="CLEAR",
            items=[
                EvidenceItem(
                    date_str="05 Nov 2025",
                    year=2025,
                    pramaan_id="JP2025-1111",
                    status_type="ACCEPTED",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                ),
                EvidenceItem(
                    date_str="05 Nov 2025",
                    year=2025,
                    pramaan_id="JP2025-1111",
                    status_type="PENDING",
                    source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                    is_pension_related=True,
                ),
            ],
        )
    )
    assert d_pa.pension_status.verdict == "NOT_YET_CONFIRMED"
    assert d_ap.pension_status.verdict == "NOT_YET_CONFIRMED"


def test_suspicious_sms_claiming_accepted_never_shows_green_accepted_badge() -> None:
    ext = ExtractionResult(
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="12 Nov 2025",
                year=2025,
                pramaan_id="JP2025-4444",
                status_type="ACCEPTED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                asks_for_otp_or_pin=True,
                urgent_threat=True,
                urls=["http://bit.ly/claim"],
            )
        ],
    )
    dec = evaluate_evidence(ext)
    assert dec.warning_signs.level == "HIGH_WARNING"
    assert dec.safety_priority == "WARNING_FIRST"
    assert dec.display_status == "SUSPICIOUS_UNVERIFIED"
    assert dec.display_status != "EVIDENCE_SHOWS_ACCEPTED"


def test_conservative_schema_defaults_refuse_approval() -> None:
    # Missing evidence_quality and missing source_kind/is_pension_related
    ext = ExtractionResult(items=[EvidenceItem(status_type="ACCEPTED")])
    dec = evaluate_evidence(ext)
    assert dec.pension_status.verdict != "EVIDENCE_SHOWS_ACCEPTED"
    assert dec.pension_status.verdict == "NEED_MORE_INFO"


def test_redaction_otp_variants_and_ppo_details_preserved() -> None:
    assert "123456" not in (redact_text("OTP:123456") or "")
    assert "9876" not in (redact_text("PIN=9876") or "")
    assert "१२३४५६" not in (redact_text("ओटीपी:१२३४५६") or "")
    assert "[OTP-REDACTED]" in (redact_text("OTP:123456") or "")
    assert "[OTP-REDACTED]" in (redact_text("PIN=9876") or "")
    assert "[OTP-REDACTED]" in (redact_text("ओटीपी:१२३४५६") or "")
    assert redact_text("PPO details") == "PPO details"
    assert redact_text("Please check your PPO details") == "Please check your PPO details"
    assert "987654" not in (redact_text("PPO DEL/2020/987654") or "")
