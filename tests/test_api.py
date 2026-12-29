"""API integration tests for BetaG FastAPI backend."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_and_health() -> None:
    home = client.get("/")
    assert home.status_code == 200
    assert "BetaG" in home.text

    health = client.get("/api/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["status"] == "ok"
    assert payload["mode"] in {"gemini", "mock"}
    assert len(payload["samples"]) == 3


def test_three_turn_conversation_flow() -> None:
    # Turn 1: Elder asks without photo
    r1 = client.post(
        "/api/chat",
        data={"message": "Beta, mera pension ka kaam ho gaya kya?", "language": "hinglish"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"
    assert d1["follow_up_question"]
    state1 = d1["session_state"]

    # Turn 2: Shares Meera's mixed-history fictional screenshot
    r2 = client.post(
        "/api/chat",
        data={
            "message": "Yeh mera SMS screenshot hai, dekho accept hua kya?",
            "language": "hinglish",
            "sample_id": "meera_mixed_history",
            "session_state": json.dumps(state1),
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert d2["decision"]["pension_status"]["linkage_status"] == "DIFFERENT_SUBMISSIONS"
    assert d2["decision"]["warning_signs"]["level"] == "NONE"
    # Verify Pramaan ID is masked
    raw_dump = json.dumps(d2["evidence_summary_masked"])
    assert "JP2025-4491" not in raw_dump
    assert "XXXX4491" in raw_dump
    state2 = d2["session_state"]

    # Turn 3: Follow-up answer with no extra SMS
    r3 = client.post(
        "/api/chat",
        data={
            "message": "Nahi beta, bas yahi message aaya hai.",
            "language": "hinglish",
            "session_state": json.dumps(state2),
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert d3["decision"]["follow_up_key"] == "give_concrete_next_step"


def test_suspicious_sample_reports_separate_status_and_warning() -> None:
    r = client.post(
        "/api/chat",
        data={
            "message": "Kya yeh message sahi hai?",
            "language": "en",
            "sample_id": "pension_scam_warning",
        },
    )
    assert r.status_code == 200
    d = r.json()
    assert d["decision"]["pension_status"]["verdict"] == "ACTION_NEEDED"
    assert d["decision"]["warning_signs"]["level"] == "HIGH_WARNING"
    assert d["decision"]["safety_priority"] == "WARNING_FIRST"
    assert d["decision"]["warning_signs"]["disclaimer"]


def test_tts_mock_fallback_is_honest() -> None:
    r = client.post("/api/tts", json={"text": "Namaste Meera ji.", "language": "hinglish"})
    assert r.status_code == 200
    data = r.json()
    assert data["available"] is False
    assert data["fallback"] == "browser_speech"


def test_audio_upload_in_mock_mode_does_not_fake_transcription() -> None:
    fake_audio = b"\x1a\x45\xdf\xa3" + (b"\x00" * 300)
    r = client.post(
        "/api/chat",
        data={"message": "", "language": "hinglish"},
        files={"audio": ("voice_note.webm", fake_audio, "audio/webm")},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "mock"
    assert d["audio_transcript_masked"] is None
    assert d["audio_notice"] is not None
    assert "mock mode" in d["audio_notice"].lower()
    assert d["decision"]["pension_status"]["verdict"] == "NEED_MORE_INFO"


def test_meera_complete_journey_handoff_has_no_raw_pii_or_bank_assumption() -> None:
    r1 = client.post("/api/chat", data={"message": "Beta, mera Jeevan Pramaan ho gaya kya?", "language": "hinglish"})
    assert r1.status_code == 200
    s1 = r1.json()["session_state"]

    r2 = client.post(
        "/api/chat",
        data={"message": "Yeh mera SMS screenshot hai.", "language": "hinglish", "sample_id": "meera_mixed_history", "session_state": json.dumps(s1)},
    )
    assert r2.status_code == 200
    s2 = r2.json()["session_state"]

    r3 = client.post(
        "/api/chat",
        data={"message": "Nahi beta, main akeli rehti hoon. Mujhe PDF kholna nahi aata.", "language": "hinglish", "session_state": json.dumps(s2)},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["decision"]["pension_status"]["verdict"] == "NOT_YET_CONFIRMED"
    assert d3["decision"]["user_situation"] == "LIVES_ALONE_OR_NO_PDF"
    assert "Central Bank CPPC" in d3["decision"]["known_agencies"]
    guidance = d3["handoff"]["agency_guidance"].lower()
    # Must NOT blindly guess the receiving bank is always the deciding authority
    assert "final authority nahi" in guidance or "not always" in guidance
    assert "sparsh" in guidance
    assert d3["handoff"]["offline_support_options"]
    assert d3["spoken_text"]
    assert "http" not in d3["handoff"]["trusted_person_message"].lower()
    assert "jp2025" not in d3["handoff"]["trusted_person_message"].lower()
