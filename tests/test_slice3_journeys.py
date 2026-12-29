"""Complete 6-journey judge evaluation suite using fresh original fictional cases."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.decision_engine import evaluate_evidence
from app.main import app
from app.schemas import EvidenceItem, ExtractionResult
from app.tts_service import ensure_wav_bytes

client = TestClient(app)


def test_journey1_new_id_then_old_acceptance_and_reverse() -> None:
    new_sms = "09 Nov 2026: Your Jeevan Pramaan ID JP2026-5201 generated successfully."
    old_sms = "04 Nov 2025: Your DLC JP2025-1904 was accepted by PNB CPPC."

    # Order A: new first -> old second
    t1a = client.post("/api/chat", data={"message": new_sms, "language": "hinglish"}).json()
    t2a = client.post("/api/chat", data={"message": old_sms, "language": "hinglish", "session_state": json.dumps(t1a["session_state"])}).json()

    # Order B: old first -> new second
    t1b = client.post("/api/chat", data={"message": old_sms, "language": "hinglish"}).json()
    t2b = client.post("/api/chat", data={"message": new_sms, "language": "hinglish", "session_state": json.dumps(t1b["session_state"])}).json()

    for res in (t2a, t2b):
        assert res["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
        assert res["decision"]["display_status"] == "NOT_YET_CONFIRMED"
        assert len(res["timeline"]) == 2
        assert "2025" in res["timeline"][0]["date_label"]
        assert "2026" in res["timeline"][1]["date_label"]
        assert res["quick_replies"]


def test_journey2_linked_pending_progresses_to_acceptance_both_orders() -> None:
    pending_sms = "02 Nov 2025: Jeevan Pramaan ID JP2025-6104 pending with Bank of Baroda CPPC."
    accepted_sms = "06 Nov 2025: Jeevan Pramaan ID JP2025-6104 accepted by Bank of Baroda CPPC."

    # Order A: pending -> accepted
    a1 = client.post("/api/chat", data={"message": pending_sms, "language": "en"}).json()
    a2 = client.post("/api/chat", data={"message": accepted_sms, "language": "en", "session_state": json.dumps(a1["session_state"])}).json()
    # Order B: accepted -> pending (retroactively discovered)
    b1 = client.post("/api/chat", data={"message": accepted_sms, "language": "en"}).json()
    b2 = client.post("/api/chat", data={"message": pending_sms, "language": "en", "session_state": json.dumps(b1["session_state"])}).json()

    assert a2["decision"]["pension_status"]["verdict"] == "EVIDENCE_SHOWS_ACCEPTED"
    assert b2["decision"]["pension_status"]["verdict"] == "EVIDENCE_SHOWS_ACCEPTED"
    assert a2["decision"]["pension_status"]["linkage_status"] == "LINKED"
    assert b2["decision"]["pension_status"]["linkage_status"] == "LINKED"


def test_journey3_agency_mismatch_living_alone_hindi_parity() -> None:
    t1 = client.post(
        "/api/chat",
        data={
            "message": "18 Nov 2025: DLC Pramaan ID JP2025-3309 rejected due to SAMPANN agency mismatch.",
            "language": "hi",
        },
    ).json()
    assert t1["decision"]["pension_status"]["verdict"] == "ACTION_NEEDED"
    t2 = client.post(
        "/api/chat",
        data={
            "message": "मैं अकेली रहती हूँ और मुझे PDF खोलना नहीं आता।",
            "language": "hi",
            "session_state": json.dumps(t1["session_state"]),
        },
    ).json()
    assert t2["decision"]["pension_status"]["verdict"] == "ACTION_NEEDED"
    assert t2["decision"]["user_situation"] == "LIVES_ALONE_OR_NO_PDF"
    # Genuine Devanagari parity across reply AND handoff scripts
    assert any("\u0900" <= ch <= "\u097f" for ch in t2["assistant_message"])
    assert any("\u0900" <= ch <= "\u097f" for ch in t2["handoff"]["office_spoken_script"])
    assert any("\u0900" <= ch <= "\u097f" for ch in t2["handoff"]["trusted_person_message"])


def test_journey4_misleading_suspicious_accepted_with_otp() -> None:
    r = client.post(
        "/api/chat",
        data={
            "message": "19 Nov 2025: Your Jeevan Pramaan DLC accepted! Share OTP:123456 at http://bit.ly/claim-now urgently or pension will stop in 2 hours.",
            "language": "hi",
        },
    ).json()
    assert r["decision"]["warning_signs"]["level"] == "HIGH_WARNING"
    assert r["decision"]["display_status"] == "SUSPICIOUS_UNVERIFIED"
    assert "123456" not in json.dumps(r)
    assert "स्वीकार" not in r["assistant_message"] or "भरोसा न करें" in r["assistant_message"]


def test_journey5_voice_only_unreadable_honest_mock_fallback() -> None:
    fake_wav = ensure_wav_bytes(b"\x00\x00" * 4000, "audio/l16;rate=24000")
    assert fake_wav[:4] == b"RIFF"
    r = client.post(
        "/api/chat",
        data={"message": "", "language": "hi"},
        files={"audio": ("question.wav", fake_wav, "audio/wav")},
    ).json()
    assert r["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"
    assert r["audio_notice"] is not None
    assert r["audio_transcript_masked"] is None


def test_journey6_question_only_no_evidence() -> None:
    r = client.post(
        "/api/chat",
        data={"message": "Beta, mera pension ka kaam ho gaya kya?", "language": "hinglish"},
    ).json()
    assert r["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"
    assert r["quick_replies"]
    assert any(q["action"] == "open_photo" for q in r["quick_replies"])


def test_tts_pcm_wrapping_produces_valid_wav() -> None:
    pcm = b"\x01\x00" * 2400  # 0.1s of 16-bit mono PCM @ 24kHz
    wav = ensure_wav_bytes(pcm, "audio/l16;rate=24000")
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    assert len(wav) == len(pcm) + 44
    # Pass-through when already WAV
    assert ensure_wav_bytes(wav, "audio/wav") == wav


def test_aggregate_zero_false_approvals_across_20_non_accepted_cases() -> None:
    def _off(**kw: object) -> EvidenceItem:
        return EvidenceItem(source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT", is_pension_related=True, **kw)  # type: ignore[arg-type]

    cases = [
        # 1-4: defaults / poor quality
        ExtractionResult(items=[EvidenceItem(status_type="ACCEPTED")]),
        ExtractionResult(evidence_quality="NONE", items=[_off(status_type="ACCEPTED")]),
        ExtractionResult(evidence_quality="PARTIAL", items=[_off(status_type="ACCEPTED")]),
        ExtractionResult(evidence_quality="BLURRY", items=[_off(status_type="ACCEPTED")]),
        # 5-8: non-official source kinds
        ExtractionResult(evidence_quality="CLEAR", items=[EvidenceItem(status_type="ACCEPTED", source_kind="USER_RECOLLECTION", is_pension_related=True)]),
        ExtractionResult(evidence_quality="CLEAR", items=[EvidenceItem(status_type="ACCEPTED", source_kind="QUESTION_OR_CONVERSATION", is_pension_related=True)]),
        ExtractionResult(evidence_quality="CLEAR", items=[EvidenceItem(status_type="ACCEPTED", source_kind="NON_PENSION_MESSAGE", is_pension_related=False)]),
        ExtractionResult(evidence_quality="CLEAR", items=[EvidenceItem(status_type="ACCEPTED", source_kind="UNKNOWN", is_pension_related=True)]),
        # 9-12: ID generated / pending / rejected / unknown
        ExtractionResult(evidence_quality="CLEAR", items=[_off(date_str="01 Nov 2026", year=2026, status_type="PRAMAAN_ID_GENERATED")]),
        ExtractionResult(evidence_quality="CLEAR", items=[_off(date_str="01 Nov 2026", year=2026, status_type="PENDING")]),
        ExtractionResult(evidence_quality="CLEAR", items=[_off(date_str="01 Nov 2026", year=2026, status_type="REJECTED")]),
        ExtractionResult(evidence_quality="CLEAR", items=[_off(status_type="UNKNOWN")]),
        # 13-16: chronology & linkage traps
        ExtractionResult(evidence_quality="CLEAR", items=[
            _off(date_str="13 Nov 2025", year=2025, pramaan_id="JP2025-1", status_type="ACCEPTED"),
            _off(year=2026, pramaan_id="JP2026-2", status_type="PRAMAAN_ID_GENERATED"),
        ]),
        ExtractionResult(evidence_quality="CLEAR", items=[
            _off(date_str="13 Nov 2025", year=2025, pramaan_id="JP2025-1", status_type="ACCEPTED"),
            _off(year=2025, pramaan_id="JP2025-2", status_type="PRAMAAN_ID_GENERATED"),
        ]),
        ExtractionResult(evidence_quality="CLEAR", items=[
            _off(pramaan_id="JP2025-5", status_type="REJECTED"),
            _off(pramaan_id="JP2025-5", status_type="ACCEPTED"),
        ]),
        ExtractionResult(evidence_quality="CLEAR", items=[
            _off(date_str="05 Nov 2025", year=2025, pramaan_id="JP2025-9", status_type="PENDING"),
            _off(date_str="05 Nov 2025", year=2025, pramaan_id="JP2025-9", status_type="ACCEPTED"),
        ]),
        # 17-19: unlinked & uncertain
        ExtractionResult(evidence_quality="CLEAR", items=[_off(status_type="ACCEPTED"), _off(status_type="PRAMAAN_ID_GENERATED")]),
        ExtractionResult(evidence_quality="CLEAR", same_submission_uncertain=True, items=[_off(date_str="01 Nov 2026", year=2026, status_type="ACCEPTED")]),
        ExtractionResult(evidence_quality="CLEAR", items=[
            _off(date_str="01 Nov 2024", year=2024, pramaan_id="JP2024-A", status_type="ACCEPTED"),
            _off(date_str="01 Nov 2025", year=2025, pramaan_id="JP2025-B", status_type="ACCEPTED"),
            _off(year=2026, pramaan_id="JP2026-C", status_type="PRAMAAN_ID_GENERATED"),
        ]),
        # 20: suspicious scam claiming accepted (display_status must NEVER be green accepted!)
        ExtractionResult(evidence_quality="CLEAR", items=[
            _off(date_str="12 Nov 2025", year=2025, status_type="ACCEPTED", asks_for_otp_or_pin=True),
        ]),
    ]
    false_displayed_approvals = sum(
        1 for c in cases if evaluate_evidence(c).display_status == "EVIDENCE_SHOWS_ACCEPTED"
    )
    assert len(cases) == 20
    assert false_displayed_approvals == 0
