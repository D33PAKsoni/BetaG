"""FastAPI server for BetaG (बेटा जी) — Slice 3 Multi-Turn Voice-First Companion.

Stateless, tamper-evident backend:
- Zero database persistence; zero logging of raw user text, voice notes, images, or PII.
- Multi-turn Evidence Ledger travels inside an HMAC-signed `session_token` so forged
  or tampered client history is rejected.
- Async Gemini extraction & TTS keep the event loop responsive for concurrent demos.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.decision_engine import evaluate_evidence
from app.gemini_extractor import (
    GeminiServiceError,
    MAX_PROMPT_MESSAGE_CHARS,
    extract_evidence_async,
    get_runtime_mode,
    get_verifier_model,
    has_prompt_injection_cue,
    is_agentic_verify_enabled,
    normalize_audio_mime,
)
from app.ledger import (
    ledger_to_evidence_items,
    merge_evidence_into_ledger,
    new_session_salt,
    sign_session_payload,
    verify_session_token,
)
from app.pii_masker import mask_evidence_item, redact_text
from app.response_builder import build_response
from app.schemas import (
    AgenticCheckSummary,
    ChatResponse,
    LanguageCode,
    LedgerRecord,
    SessionState,
    TTSRequest,
)
from app.telemetry import log_event
from app.tts_service import get_tts_mode, synthesize_speech_async

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"
SAMPLES_DIR = STATIC_DIR / "demo_samples"

load_dotenv(ROOT_DIR / ".env")

SAMPLE_METADATA: dict[str, dict[str, str]] = {
    "meera_mixed_history": {
        "label": "Meera's mixed SMS (2024 Accepted vs 2025 ID)",
        "filename": "meera_mixed_history.png",
    },
    "sparsh_rejection": {
        "label": "SPARSH agency mismatch rejection",
        "filename": "sparsh_rejection.png",
    },
    "pension_scam_warning": {
        "label": "Suspicious pension SMS (OTP + APK + urgency)",
        "filename": "pension_scam_warning.png",
    },
}

ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/m4a",
    "audio/wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/aac",
    "audio/flac",
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_SESSION_STATE_BYTES = 32 * 1024
APP_VERSION = "0.4.0"

app = FastAPI(title="BetaG — Digital Companion for India's Elders", version=APP_VERSION)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.webmanifest")
async def pwa_manifest() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "manifest.webmanifest",
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
async def service_worker() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Service-Worker-Allowed": "/",
        },
    )


@app.get("/favicon.ico")
async def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "icons" / "favicon-32.png", media_type="image/png")


@app.get("/share-target")
async def share_target_get_redirect() -> RedirectResponse:
    """Graceful redirect if /share-target is opened directly or refreshed."""
    return RedirectResponse(
        url="/",
        status_code=303,
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@app.post("/share-target")
async def share_target_server_fallback() -> RedirectResponse:
    """Zero-PII server fallback if Web Share Target POST hits backend before SW activation.

    Intentionally discards request body without reading, logging, or echoing any user text/PII
    into URLs or structured logs, and redirects cleanly back to the PWA composer.
    """
    log_event(
        "share_target_server_fallback",
        severity="INFO",
        status_code=303,
    )
    return RedirectResponse(
        url="/?share_fallback=1",
        status_code=303,
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@app.get("/__betag_share_claim__")
async def share_claim_server_fallback() -> JSONResponse:
    """Virtual claim route belongs to sw.js; return clean 404 JSON if SW is inactive."""
    return JSONResponse(
        content={"found": False},
        status_code=404,
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@app.get("/api/health")
async def health() -> dict[str, object]:
    mode, model_id = get_runtime_mode()
    tts_mode, tts_model = get_tts_mode()
    verifier_model = get_verifier_model(model_id) if (mode == "gemini" and model_id) else None
    return {
        "status": "ok",
        "version": APP_VERSION,
        "mode": mode,
        "model": model_id,
        "verifier_model": verifier_model,
        "agentic_verify_enabled": is_agentic_verify_enabled(),
        "billing_guard": "free_tier_ai_studio_default",
        "tts_mode": tts_mode,
        "tts_model": tts_model,
        "samples": [
            {"id": sid, "label": meta["label"], "image_url": f"/static/demo_samples/{meta['filename']}"}
            for sid, meta in SAMPLE_METADATA.items()
        ],
    }


@app.post("/api/reset")
async def reset() -> dict[str, str]:
    return {"status": "reset_ok"}


def _load_verified_session(raw_state: Optional[str]) -> tuple[SessionState, list[LedgerRecord], str]:
    """Return authoritative (prior_state, ledger_records, session_salt) from signed token.

    If client JSON is missing, malformed, or HMAC-tampered, start fresh rather than
    trusting unsigned client-claimed verdicts or items.
    """
    if not raw_state or not raw_state.strip():
        return SessionState(), [], new_session_salt()
    try:
        client_obj = json.loads(raw_state)
        token = client_obj.get("session_token") if isinstance(client_obj, dict) else None
    except Exception:
        return SessionState(), [], new_session_salt()

    verified = verify_session_token(token)
    if not verified:
        return SessionState(), [], new_session_salt()

    try:
        salt = str(verified.get("salt") or new_session_salt())
        ledger = [LedgerRecord.model_validate(r) for r in verified.get("ledger", [])]
        state = SessionState(
            session_token=token,
            turn_count=int(verified.get("turn_count", 0)),
            last_verdict=verified.get("last_verdict"),
            last_warning_level=verified.get("last_warning_level", "NONE"),
            last_warning_signals=list(verified.get("last_warning_signals", [])),
            last_linkage_status=verified.get("last_linkage_status"),
            last_pramaan_id_masked=verified.get("last_pramaan_id_masked"),
            last_agency=verified.get("last_agency"),
            last_known_agencies=list(verified.get("last_known_agencies", [])),
            last_rejection_reason=verified.get("last_rejection_reason"),
            last_follow_up_key=verified.get("last_follow_up_key"),
            last_user_lives_alone=bool(verified.get("last_user_lives_alone", False)),
            reconciled_item_count=len(ledger),
        )
        return state, ledger, salt
    except Exception:
        return SessionState(), [], new_session_salt()


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    message: str = Form(default=""),
    language: str = Form(default="hinglish"),
    session_state: str = Form(default=""),
    sample_id: str = Form(default=""),
    image: Optional[UploadFile] = File(default=None),
    audio: Optional[UploadFile] = File(default=None),
) -> ChatResponse:
    started = time.perf_counter()
    request_id = uuid.uuid4().hex[:12]
    lang: LanguageCode = language if language in {"hi", "hinglish", "en"} else "hinglish"

    if len(message) > MAX_PROMPT_MESSAGE_CHARS:
        log_event(
            "chat_validation_error",
            severity="WARNING",
            request_id=request_id,
            status_code=400,
            reason="message_too_long",
            language=lang,
        )
        raise HTTPException(
            status_code=400,
            detail=f"Message is too long (max {MAX_PROMPT_MESSAGE_CHARS} characters).",
        )

    if len(session_state.encode("utf-8")) > MAX_SESSION_STATE_BYTES:
        session_state = ""

    prior_state, prior_ledger, session_salt = _load_verified_session(session_state)

    image_bytes: Optional[bytes] = None
    image_mime: Optional[str] = None
    audio_bytes: Optional[bytes] = None
    audio_mime: Optional[str] = None
    clean_sample_id = sample_id.strip() or None
    sample_label: Optional[str] = None

    if clean_sample_id:
        meta = SAMPLE_METADATA.get(clean_sample_id)
        if not meta:
            log_event(
                "chat_validation_error",
                severity="WARNING",
                request_id=request_id,
                status_code=400,
                reason="unknown_sample_id",
                language=lang,
            )
            raise HTTPException(status_code=400, detail="Unknown sample_id")
        sample_label = meta["label"]
        sample_path = SAMPLES_DIR / meta["filename"]
        if sample_path.exists():
            image_bytes = sample_path.read_bytes()
            image_mime = "image/png"
    elif image is not None and image.filename:
        if image.content_type not in ALLOWED_IMAGE_TYPES:
            log_event(
                "chat_validation_error",
                severity="WARNING",
                request_id=request_id,
                status_code=400,
                reason="invalid_image_type",
                language=lang,
            )
            raise HTTPException(
                status_code=400,
                detail="Please upload a PNG, JPEG, or WebP screenshot/photo.",
            )
        content = await image.read()
        if len(content) > MAX_IMAGE_BYTES:
            log_event(
                "chat_validation_error",
                severity="WARNING",
                request_id=request_id,
                status_code=400,
                reason="image_too_large",
                language=lang,
            )
            raise HTTPException(status_code=400, detail="Image is too large (max 8 MB).")
        image_bytes = content
        image_mime = image.content_type

    if audio is not None and audio.filename:
        norm_mime = normalize_audio_mime(audio.content_type)
        if not norm_mime or norm_mime not in ALLOWED_AUDIO_TYPES:
            log_event(
                "chat_validation_error",
                severity="WARNING",
                request_id=request_id,
                status_code=400,
                reason="invalid_audio_type",
                language=lang,
            )
            raise HTTPException(
                status_code=400,
                detail="This audio format is not supported. Please type your question.",
            )
        acontent = await audio.read()
        if len(acontent) > MAX_AUDIO_BYTES:
            log_event(
                "chat_validation_error",
                severity="WARNING",
                request_id=request_id,
                status_code=400,
                reason="audio_too_large",
                language=lang,
            )
            raise HTTPException(status_code=400, detail="Voice note is too long (max 10 MB).")
        if len(acontent) < 100:
            log_event(
                "chat_validation_error",
                severity="WARNING",
                request_id=request_id,
                status_code=400,
                reason="audio_empty",
                language=lang,
            )
            raise HTTPException(status_code=400, detail="Voice note was empty. Please try speaking again.")
        audio_bytes = acontent
        audio_mime = norm_mime

    if not message.strip() and not image_bytes and not audio_bytes and not clean_sample_id:
        log_event(
            "chat_validation_error",
            severity="WARNING",
            request_id=request_id,
            status_code=400,
            reason="empty_input",
            language=lang,
        )
        raise HTTPException(
            status_code=400,
            detail="Please speak, type a question, or attach a screenshot.",
        )

    injection_cue = has_prompt_injection_cue(message)
    try:
        extraction = await extract_evidence_async(
            message=message,
            language=lang,
            image_bytes=image_bytes,
            image_mime_type=image_mime,
            audio_bytes=audio_bytes,
            audio_mime_type=audio_mime,
            sample_id=clean_sample_id,
            prior_state=prior_state,
        )
    except GeminiServiceError as exc:
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        log_event(
            "gemini_service_error",
            severity="ERROR",
            request_id=request_id,
            status_code=503,
            latency_ms=latency_ms,
            language=lang,
            has_image=bool(image_bytes),
            has_audio=bool(audio_bytes),
            injection_cue_detected=injection_cue,
            error_type=type(exc).__name__,
        )
        err_msg = {
            "hi": "अभी AI सेवा धीमी है या संपर्क नहीं हो पाया। आपका मैसेज सुरक्षित है — कृपया फिर से कोशिश करें।",
            "hinglish": "Abhi AI service slow hai ya connect nahi hui. Aapka draft safe hai — kripya retry karein.",
            "en": "The AI service is temporarily slow or unavailable. Your draft is still ready — please retry.",
        }[lang]
        raise HTTPException(status_code=503, detail=err_msg)

    has_custom_image_in_mock = (
        extraction.extraction_mode == "mock"
        and bool(image_bytes)
        and not clean_sample_id
        and not extraction.items
    )

    next_turn = prior_state.turn_count + 1
    updated_ledger = merge_evidence_into_ledger(
        existing_ledger=prior_ledger,
        new_items=extraction.items,
        evidence_quality=extraction.evidence_quality,
        turn_number=next_turn,
        session_salt=session_salt,
    )
    reconciled_pool = ledger_to_evidence_items(updated_ledger)

    decision = evaluate_evidence(
        extraction,
        prior_state=prior_state,
        reconciled_items=None if has_custom_image_in_mock else reconciled_pool,
        language=lang,
    )

    audio_notice: Optional[str] = None
    if extraction.audio_received and not extraction.audio_understood:
        if extraction.extraction_mode == "mock":
            audio_notice = {
                "hi": "आपका वॉइस नोट इस डिवाइस पर रिकॉर्ड हुआ। अभी Mock Mode है, इसलिए लाइव Gemini ऑडियो समझ चालू नहीं है — कृपया छोटा टेक्स्ट लिखें या डेमो चुनें।",
                "hinglish": "Aapka voice note local record ho gaya. Abhi Mock Mode hai, isliye live Gemini audio understanding active nahi hai — kripya chhota text likhein ya demo chunein.",
                "en": "Your voice note was recorded locally. In Mock Mode, live Gemini audio understanding is not connected yet — please type a short line or try a demo scenario.",
            }[lang]
        else:
            audio_notice = {
                "hi": "आवाज़ साफ़ नहीं समझ आई। कृपया फिर से बोलें या छोटा संदेश लिख दें।",
                "hinglish": "Aawaz saaf nahi samajh aayi. Kripya dobara bolein ya chhota text likh dein.",
                "en": "I couldn't clearly understand the voice note. Please try speaking again or type a short message.",
            }[lang]

    assistant_message, spoken_text, follow_up_question, next_step, handoff, quick_replies = build_response(
        decision=decision,
        extraction=extraction,
        language=lang,
        prior_state=prior_state,
        has_custom_image_in_mock=has_custom_image_in_mock,
    )

    masked_items = [mask_evidence_item(it) for it in extraction.items]
    latest_pramaan_masked = next(
        (r.pramaan_id_masked for r in reversed(updated_ledger) if r.pramaan_id_masked),
        None,
    )
    latest_agency = decision.known_agencies[-1] if decision.known_agencies else prior_state.last_agency
    latest_rejection = next(
        (r.rejection_reason_masked for r in reversed(updated_ledger) if r.rejection_reason_masked),
        prior_state.last_rejection_reason,
    )

    signed_payload = {
        "salt": session_salt,
        "turn_count": next_turn,
        "ledger": [r.model_dump() for r in updated_ledger],
        "last_verdict": decision.pension_status.verdict,
        "last_warning_level": decision.warning_signs.level,
        "last_warning_signals": list(decision.warning_signs.signals),
        "last_linkage_status": decision.pension_status.linkage_status,
        "last_pramaan_id_masked": latest_pramaan_masked,
        "last_agency": latest_agency,
        "last_known_agencies": list(decision.known_agencies),
        "last_rejection_reason": latest_rejection,
        "last_follow_up_key": decision.follow_up_key,
        "last_user_lives_alone": (
            decision.user_situation == "LIVES_ALONE_OR_NO_PDF"
            or prior_state.last_user_lives_alone
        ),
    }
    new_token = sign_session_payload(signed_payload)

    updated_state = SessionState(
        session_token=new_token,
        turn_count=next_turn,
        recent_turns=[],  # Keep client payload minimal; full history lives in UI DOM only
        last_verdict=decision.pension_status.verdict,
        last_warning_level=decision.warning_signs.level,
        last_warning_signals=list(decision.warning_signs.signals),
        last_linkage_status=decision.pension_status.linkage_status,
        last_pramaan_id_masked=latest_pramaan_masked,
        last_agency=latest_agency,
        last_known_agencies=list(decision.known_agencies),
        last_rejection_reason=latest_rejection,
        last_follow_up_key=decision.follow_up_key,
        last_user_lives_alone=bool(signed_payload["last_user_lives_alone"]),
        reconciled_item_count=len(updated_ledger),
        last_items_masked=masked_items if masked_items else prior_state.last_items_masked,
    )

    layers_applied = (
        ["1_extractor_agent"]
        + (["2_verifier_critic_agent"] if extraction.verifier_invoked else [])
        + [
            "3_hmac_pii_ledger",
            "4_deterministic_decision_engine",
            "5_guardrailed_response_builder",
        ]
        if extraction.extraction_mode == "gemini"
        else [
            "1_conservative_mock_parser",
            "2_hmac_pii_ledger",
            "3_deterministic_decision_engine",
            "4_guardrailed_response_builder",
        ]
    )
    agentic_summary = AgenticCheckSummary(
        architecture=(
            "two_agent_plus_deterministic_engine"
            if extraction.extraction_mode == "gemini"
            else "mock_plus_deterministic_engine"
        ),
        verifier_invoked=extraction.verifier_invoked,
        verification_status=extraction.verification_status,
        trigger_reasons=list(extraction.verifier_trigger_reasons),
        issues_corrected=list(extraction.verifier_issues_corrected),
        layers_applied=layers_applied,
    )

    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    log_event(
        "chat_completed",
        severity="WARNING" if injection_cue else "INFO",
        request_id=request_id,
        status_code=200,
        latency_ms=latency_ms,
        language=lang,
        mode=extraction.extraction_mode,
        model_used=extraction.model_used,
        has_image=bool(image_bytes),
        has_audio=bool(audio_bytes),
        has_sample=bool(clean_sample_id),
        verifier_invoked=extraction.verifier_invoked,
        verification_status=extraction.verification_status,
        trigger_count=len(extraction.verifier_trigger_reasons),
        issues_corrected_count=len(extraction.verifier_issues_corrected),
        injection_cue_detected=injection_cue,
        verdict=decision.pension_status.verdict,
        display_status=decision.display_status,
        warning_level=decision.warning_signs.level,
        safety_priority=decision.safety_priority,
        reconciled_item_count=len(updated_ledger),
    )

    return ChatResponse(
        assistant_message=assistant_message,
        spoken_text=spoken_text,
        follow_up_question=follow_up_question,
        next_step=next_step,
        timeline=decision.timeline,
        quick_replies=quick_replies,
        handoff=handoff,
        decision=decision,
        evidence_summary_masked=masked_items,
        session_state=updated_state,
        mode=extraction.extraction_mode,
        model_used=extraction.model_used,
        agentic_check=agentic_summary,
        audio_transcript_masked=redact_text(extraction.audio_transcript),
        audio_notice=audio_notice,
        sample_label=sample_label,
    )


@app.post("/api/tts")
async def tts(payload: TTSRequest) -> Response:
    started = time.perf_counter()
    wav_bytes, source, model_used = await synthesize_speech_async(payload.text, payload.language)
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    log_event(
        "tts_completed",
        severity="INFO",
        status_code=200,
        latency_ms=latency_ms,
        language=payload.language,
        tts_source=source,
        tts_model=model_used,
    )
    if wav_bytes:
        return Response(
            content=wav_bytes,
            media_type="audio/wav",
            headers={
                "X-BetaG-TTS-Source": source,
                "X-BetaG-TTS-Model": model_used or "",
            },
        )
    return Response(
        content=json.dumps({"available": False, "fallback": "browser_speech", "source": source}),
        media_type="application/json",
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=False)
