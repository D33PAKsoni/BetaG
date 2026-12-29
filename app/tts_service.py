"""Non-blocking async TTS synthesis for BetaG using Gemini TTS (v1beta).

Checks returned audio format and wraps headerless 24kHz mono 16-bit PCM (`audio/l16`)
into a playable RIFF WAV container before serving to browsers. Falls back honestly
to `browser_speech` whenever credentials or TTS access are unavailable.
"""

from __future__ import annotations

import asyncio
import io
import os
import re
import wave
from typing import Optional

from app.gemini_extractor import create_genai_client, get_runtime_mode
from app.pii_masker import assert_safe_for_sharing
from app.schemas import LanguageCode

DEFAULT_TTS_MODEL = "gemini-3.8-flash-lite-tts"


def ensure_wav_bytes(data: bytes, mime_type: Optional[str] = None) -> bytes:
    """Return valid RIFF WAV bytes (pass-through if already WAV, else wrap raw L16 PCM)."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return data
    sample_rate = 24000
    if mime_type:
        m = re.search(r"rate=(\d+)", mime_type)
        if m:
            sample_rate = int(m.group(1))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(data)
    return buf.getvalue()


def get_tts_mode() -> tuple[str, Optional[str]]:
    mode, _ = get_runtime_mode()
    if mode != "gemini":
        return "browser_speech", None
    tts_model = os.getenv("BETAG_TTS_MODEL", DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
    return "gemini_tts", tts_model


def synthesize_speech(text: str, language: LanguageCode = "hinglish") -> tuple[Optional[bytes], str, Optional[str]]:
    """Synchronous Gemini TTS call returning (wav_bytes | None, source, model_used)."""
    safe_text = assert_safe_for_sharing(text, strip_urls=True)[:600]
    if not safe_text:
        return None, "browser_speech", None

    tts_mode, tts_model = get_tts_mode()
    if tts_mode != "gemini_tts" or not tts_model:
        return None, "browser_speech", None

    try:
        from google.genai import types

        client = create_genai_client(api_version="v1beta")
        style = "warm, patient, slow, respectful, reassuring Indian tone for an elderly listener"
        response = client.models.generate_content(
            model=tts_model,
            contents=[
                types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            text=safe_text,
                            speech_metadata=types.SpeechMetadata(style=style),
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
        for cand in response.candidates or []:
            content = getattr(cand, "content", None)
            for part in getattr(content, "parts", None) or []:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    wav = ensure_wav_bytes(inline.data, getattr(inline, "mime_type", None))
                    return wav, "gemini_tts", tts_model
    except Exception:
        pass

    return None, "browser_speech", None


async def synthesize_speech_async(
    text: str,
    language: LanguageCode = "hinglish",
    timeout_seconds: float = 12.0,
) -> tuple[Optional[bytes], str, Optional[str]]:
    """Non-blocking wrapper for FastAPI routes."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(synthesize_speech, text, language),
            timeout=timeout_seconds,
        )
    except Exception:
        return None, "browser_speech", None
