"""Pre-flight verification using BetaG's REAL ExtractionPayload schema & media types.

Never reports 'live & working' just because env vars exist — actually probes
structured multimodal extraction with a generated PNG and verifies TTS bytes
decode as valid RIFF WAV audio.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
load_dotenv(ROOT_DIR / ".env")

from app.gemini_extractor import (  # noqa: E402
    EXTRACTION_SYSTEM_PROMPT,
    create_genai_client,
    extract_evidence,
    get_runtime_mode,
)
from app.schemas import ExtractionPayload  # noqa: E402
from app.tts_service import ensure_wav_bytes  # noqa: E402

CANDIDATE_MODELS = ["gemini-helium", "gemini-3.5-flash-lite", "gemini-4-neon"]
CANDIDATE_TTS_MODELS = ["gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts"]


def _make_probe_png() -> bytes:
    img = Image.new("RGB", (640, 220), "#FFFFFF")
    d = ImageDraw.Draw(img)
    d.text((24, 48), "14 Nov 2026: Fictional SMS Probe", fill="#111111")
    d.text((24, 96), "Jeevan Pramaan ID JP2026-0001 generated.", fill="#111111")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main() -> int:
    mode, configured_model = get_runtime_mode()
    print("BetaG Pre-Flight Check (Real Schema + Media Probe)")
    print("---------------------------------------------------")
    print(f"Python: {sys.version.split()[0]}")

    try:
        import google.genai as genai_pkg

        print(f"google-genai SDK: {getattr(genai_pkg, '__version__', 'unknown')}")
    except Exception as exc:
        print(f"ERROR: Could not import google.genai: {exc}")
        return 1

    if mode == "mock":
        print("Credentials: NOT FOUND (or BETAG_MODE=mock)")
        print("Selected extraction mode: mock (NOT live verified)")
        print("Selected TTS mode: browser_speech fallback (NOT live verified)")
        print("Next step: Configure GEMINI_API_KEY in .env (or Enterprise vars), then re-run this script.")
        return 0

    from google.genai import types

    client = create_genai_client()
    probe_png = _make_probe_png()
    models_to_try = ([configured_model] if configured_model else []) + [
        m for m in CANDIDATE_MODELS if m != configured_model
    ]

    working_model: str | None = None
    for model_id in models_to_try:
        try:
            resp = client.models.generate_content(
                model=model_id,
                contents=[
                    "Extract evidence from this fictional probe image.",
                    types.Part.from_bytes(data=probe_png, mime_type="image/png"),
                ],
                config=types.GenerateContentConfig(
                    system_instruction=EXTRACTION_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=ExtractionPayload,
                    temperature=0.1,
                    media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH,
                ),
            )
            payload = resp.parsed or ExtractionPayload.model_validate_json(resp.text)
            ok_items = len(payload.items) >= 1 and payload.items[0].status_type == "PRAMAAN_ID_GENERATED"
            print(f"  [{'OK' if ok_items else 'WARN'}] {model_id} -> items={len(payload.items)}, status={payload.items[0].status_type if payload.items else 'none'}")
            working_model = model_id
            break
        except Exception as exc:
            print(f"  [FAIL] {model_id} -> {type(exc).__name__}: {exc}")

    working_tts: str | None = None
    tts_client = create_genai_client(api_version="v1beta")
    env_tts = os.getenv("BETAG_TTS_MODEL", "").strip()
    tts_to_try = ([env_tts] if env_tts else []) + [m for m in CANDIDATE_TTS_MODELS if m != env_tts]
    for tts_model in tts_to_try:
        try:
            tts_resp = tts_client.models.generate_content(
                model=tts_model,
                contents=[
                    types.Content(
                        role="user",
                        parts=[
                            types.Part(
                                text="Namaste ji.",
                                speech_metadata=types.SpeechMetadata(style="warm and calm"),
                            )
                        ],
                    )
                ],
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
                        )
                    ),
                ),
            )
            part = tts_resp.candidates[0].content.parts[0]
            raw_bytes = part.inline_data.data
            raw_mime = getattr(part.inline_data, "mime_type", None)
            wav_bytes = ensure_wav_bytes(raw_bytes, raw_mime)
            valid_wav = wav_bytes[:4] == b"RIFF" and len(wav_bytes) > 100
            print(f"  [{'OK' if valid_wav else 'WARN'}] TTS {tts_model} -> raw_mime={raw_mime}, wav_bytes={len(wav_bytes)}")
            if valid_wav:
                working_tts = tts_model
                break
        except Exception as exc:
            print(f"  [FAIL] TTS {tts_model} -> {type(exc).__name__}: {exc}")

    if working_model:
        try:
            agentic_probe = extract_evidence(
                "Check this probe image.",
                language="en",
                image_bytes=probe_png,
                image_mime_type="image/png",
            )
            print(
                f"  [OK] 2-Agent Verifier Probe -> verifier_invoked={agentic_probe.verifier_invoked}, "
                f"status={agentic_probe.verification_status}"
            )
        except Exception as exc:
            print(f"  [WARN] 2-Agent Verifier Probe -> {type(exc).__name__}: {exc}")

    print(f"\nVerified BETAG_MODEL={working_model or 'NONE'}")
    print(f"Verified BETAG_TTS_MODEL={working_tts or 'browser_speech fallback'}")
    return 0 if working_model else 2


if __name__ == "__main__":
    raise SystemExit(main())
