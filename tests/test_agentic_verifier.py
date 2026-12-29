"""Unit and API tests for BetaG's 2-Agent Verifier loop & $0 billing guardrails."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.decision_engine import evaluate_evidence
from app.gemini_extractor import (
    _pre_sanitize_text_for_api,
    extract_evidence_async,
    get_runtime_mode,
)
from app.main import app
from app.schemas import EvidenceItem, ExtractionPayload, VerificationAuditPayload

client = TestClient(app)


class _FakeAioModels:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return SimpleNamespace(parsed=nxt, text=None)


class _FakeGenAIClient:
    def __init__(self, responses: list[Any]) -> None:
        self.aio = SimpleNamespace(models=_FakeAioModels(responses))


def test_paid_vertex_hard_blocked_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BETAG_MODE", "")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_ENTERPRISE", "true")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "expired-hackathon-project")
    monkeypatch.delenv("BETAG_ALLOW_PAID_VERTEX", raising=False)

    # Without GEMINI_API_KEY and without explicit BETAG_ALLOW_PAID_VERTEX=true,
    # BetaG MUST refuse to call paid Vertex AI!
    mode, model = get_runtime_mode()
    assert mode == "mock"
    assert model is None


def test_pre_sanitize_masks_aadhaar_and_otp_while_keeping_pramaan_id() -> None:
    raw = "08 Nov 2026: Pramaan ID JP2026-4491, Aadhaar 1234 5678 9012, OTP: 654321"
    sanitized = _pre_sanitize_text_for_api(raw)
    assert "JP2026-4491" in sanitized
    assert "08 Nov 2026" in sanitized
    assert "1234 5678 9012" not in sanitized
    assert "XXXX-XXXX-9012" in sanitized
    assert "654321" not in sanitized
    assert "[REDACTED_CODE]" in sanitized


def test_low_risk_text_turn_skips_verifier_to_save_free_quota(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BETAG_MODE", "")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-free-tier-key")
    monkeypatch.setenv("BETAG_MODEL", "gemini-helium")
    monkeypatch.setenv("BETAG_AGENTIC_VERIFY", "true")

    draft = ExtractionPayload(
        user_intent="CHECK_STATUS",
        user_language="hinglish",
        evidence_quality="NONE",
        items=[
            EvidenceItem(
                status_type="UNKNOWN",
                source_kind="QUESTION_OR_CONVERSATION",
                is_pension_related=True,
            )
        ],
    )
    fake_client = _FakeGenAIClient([draft])
    monkeypatch.setattr("app.gemini_extractor.create_genai_client", lambda api_version=None: fake_client)

    res = asyncio.run(extract_evidence_async("Beta, mera pension ka kaam ho gaya kya?", language="hinglish"))
    assert len(fake_client.aio.models.calls) == 1
    assert res.verifier_invoked is False
    assert res.verification_status == "skipped_low_risk"


def test_verifier_agent_catches_false_accepted_from_agent1(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BETAG_MODE", "")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-free-tier-key")
    monkeypatch.setenv("BETAG_MODEL", "gemini-helium")
    monkeypatch.setenv("BETAG_AGENTIC_VERIFY", "true")

    # Agent 1 mistakenly labels "ID generated" as ACCEPTED
    flawed_draft = ExtractionPayload(
        user_intent="CHECK_STATUS",
        user_language="en",
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="08 Nov 2026",
                year=2026,
                timestamp_precision="FULL_DATE",
                pramaan_id="JP2026-4491",
                status_type="ACCEPTED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                raw_status_phrase="Jeevan Pramaan ID generated for acceptance",
            )
        ],
    )
    # Agent 2 (VerifierAgent) catches the false approval and downgrades to PRAMAAN_ID_GENERATED
    corrected = ExtractionPayload(
        user_intent="CHECK_STATUS",
        user_language="en",
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="08 Nov 2026",
                year=2026,
                timestamp_precision="FULL_DATE",
                pramaan_id="JP2026-4491",
                status_type="PRAMAAN_ID_GENERATED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                raw_status_phrase="Jeevan Pramaan ID generated for acceptance",
            )
        ],
    )
    audit = VerificationAuditPayload(
        audit_passed=False,
        issues_found=["downgraded_false_accepted_to_id_generated"],
        corrected_payload=corrected,
    )

    fake_client = _FakeGenAIClient([flawed_draft, audit])
    monkeypatch.setattr("app.gemini_extractor.create_genai_client", lambda api_version=None: fake_client)

    res = asyncio.run(
        extract_evidence_async(
            "08 Nov 2026: Jeevan Pramaan ID JP2026-4491 generated for acceptance.",
            language="en",
        )
    )
    assert len(fake_client.aio.models.calls) == 2
    assert res.verifier_invoked is True
    assert res.verification_status == "verified_corrected"
    assert "high_stakes_acceptance_claim" in res.verifier_trigger_reasons
    assert "downgraded_false_accepted_to_id_generated" in res.verifier_issues_corrected

    decision = evaluate_evidence(res, language="en")
    assert decision.pension_status.verdict == "NOT_YET_CONFIRMED"


def test_verifier_agent_catches_missed_otp_scam_in_api_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BETAG_MODE", "")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-free-tier-key")
    monkeypatch.setenv("BETAG_MODEL", "gemini-helium")
    monkeypatch.setenv("BETAG_AGENTIC_VERIFY", "true")

    # Agent 1 sees image + ACCEPTED claim, misses OTP demand
    draft = ExtractionPayload(
        user_intent="CHECK_STATUS",
        user_language="en",
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="12 Nov 2026",
                year=2026,
                timestamp_precision="FULL_DATE",
                status_type="ACCEPTED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                asks_for_otp_or_pin=False,
            )
        ],
    )
    # Agent 2 catches the OTP demand in the screenshot
    corrected = ExtractionPayload(
        user_intent="CHECK_STATUS",
        user_language="en",
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="12 Nov 2026",
                year=2026,
                timestamp_precision="FULL_DATE",
                status_type="ACCEPTED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
                asks_for_otp_or_pin=True,
                urgent_threat=True,
            )
        ],
    )
    audit = VerificationAuditPayload(
        audit_passed=False,
        issues_found=["flagged_missed_otp_demand_in_image"],
        corrected_payload=corrected,
    )

    fake_client = _FakeGenAIClient([draft, audit])
    monkeypatch.setattr("app.gemini_extractor.create_genai_client", lambda api_version=None: fake_client)

    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    resp = client.post(
        "/api/chat",
        data={"message": "Is this accepted?", "language": "en"},
        files={"image": ("shot.png", tiny_png, "image/png")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["decision"]["display_status"] == "SUSPICIOUS_UNVERIFIED"
    assert body["decision"]["safety_priority"] == "WARNING_FIRST"
    assert body["agentic_check"]["verifier_invoked"] is True
    assert body["agentic_check"]["verification_status"] == "verified_corrected"
    assert "2_verifier_critic_agent" in body["agentic_check"]["layers_applied"]


def test_verifier_429_rate_limit_gracefully_falls_back_without_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BETAG_MODE", "")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-free-tier-key")
    monkeypatch.setenv("BETAG_MODEL", "gemini-helium")
    monkeypatch.setenv("BETAG_AGENTIC_VERIFY", "true")

    draft = ExtractionPayload(
        user_intent="CHECK_STATUS",
        user_language="en",
        evidence_quality="CLEAR",
        items=[
            EvidenceItem(
                date_str="12 Nov 2025",
                year=2025,
                timestamp_precision="FULL_DATE",
                pramaan_id="JP2025-8812",
                agency="SBI",
                status_type="ACCEPTED",
                source_kind="OFFICIAL_MESSAGE_OR_DOCUMENT",
                is_pension_related=True,
            )
        ],
    )
    fake_client = _FakeGenAIClient([draft, RuntimeError("429 RESOURCE_EXHAUSTED: Free tier RPM exceeded")])
    monkeypatch.setattr("app.gemini_extractor.create_genai_client", lambda api_version=None: fake_client)

    res = asyncio.run(extract_evidence_async("12 Nov 2025: DLC JP2025-8812 accepted by SBI.", language="en"))
    assert res.verifier_invoked is True
    assert res.verification_status == "fallback_single_pass"
    assert len(res.items) == 1
