"""Opt-in live integration smoke test for BetaG (separate from isolated pytest).

Runs BetaG's REAL extract_evidence() + evaluate_evidence() + synthesize_speech()
against:
  1. Custom text input
  2. Fresh fictional screenshot generated outside demo presets
  3. Spoken Hinglish/Hindi voice clip (uses --audio path, OR auto-synthesizes a
     real WAV clip via Gemini TTS when --audio is omitted)
  4. Combined audio + fresh screenshot
  5. Playable RIFF WAV TTS verification
  6. Suspicious "Accepted + OTP" SMS check (expects SUSPICIOUS_UNVERIFIED)

Usage (after configuring GEMINI_API_KEY in .env or environment):
  .\\.venv\\Scripts\\python.exe scripts\\live_smoke_test.py
  .\\.venv\\Scripts\\python.exe scripts\\live_smoke_test.py --audio my_clip.wav
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
load_dotenv(ROOT_DIR / ".env")

from app.decision_engine import evaluate_evidence  # noqa: E402
from app.gemini_extractor import extract_evidence, get_runtime_mode  # noqa: E402
from app.tts_service import synthesize_speech  # noqa: E402


def _make_fresh_screenshot() -> bytes:
    img = Image.new("RGB", (720, 320), "#F4F6F5")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 720, 64), fill="#0E4D46")
    d.text((24, 20), "FICTIONAL TEST SMS (NON-PRESET)", fill="#FFFFFF")
    d.text((28, 108), "04 Nov 2025: Your Jeevan Pramaan DLC ID JP2025-3319", fill="#1B2A28")
    d.text((28, 144), "was ACCEPTED by PNB CPPC.", fill="#1B2A28")
    d.text((28, 208), "09 Nov 2026: Pramaan ID JP2026-9102 generated.", fill="#1B2A28")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Opt-in live Gemini smoke test for BetaG")
    parser.add_argument(
        "--audio",
        type=str,
        default="",
        help="Optional path to a short Hindi/Hinglish voice clip (auto-synthesizes via Gemini TTS if omitted)",
    )
    args = parser.parse_args()

    mode, model_id = get_runtime_mode()
    if mode != "gemini":
        print("SKIPPED: No live Gemini credentials configured (mode=mock).")
        print("Configure GEMINI_API_KEY in .env (or Enterprise vars) and re-run:")
        print("  .\\.venv\\Scripts\\python.exe scripts\\live_smoke_test.py")
        return 0

    audio_bytes: bytes | None = None
    audio_mime = "audio/wav"
    audio_source = "auto-synthesized via Gemini TTS"
    if args.audio:
        audio_path = Path(args.audio)
        if not audio_path.is_file():
            print(f"ERROR: Audio file not found: {audio_path}")
            print("Tip: Run without --audio to auto-generate a spoken Hindi/Hinglish WAV test clip via Gemini TTS.")
            return 1
        audio_bytes = audio_path.read_bytes()
        ext = audio_path.suffix.lower()
        audio_mime = {
            ".wav": "audio/wav",
            ".mp3": "audio/mp3",
            ".m4a": "audio/m4a",
            ".ogg": "audio/ogg",
        }.get(ext, "audio/webm")
        audio_source = str(audio_path)

    print(f"Running OPT-IN live smoke test with model={model_id}...\n")
    results: list[tuple[str, bool, str]] = []

    # 1. Custom text
    ext1 = extract_evidence("15 Nov 2026: Jeevan Pramaan ID JP2026-7788 generated. Check status later.", language="en")
    dec1 = evaluate_evidence(ext1, language="en")
    ok1 = dec1.pension_status.verdict == "NOT_YET_CONFIRMED"
    results.append(("1. Text", ok1, f"verdict={dec1.pension_status.verdict} (expected NOT_YET_CONFIRMED)"))

    # 2. Fresh non-preset screenshot
    shot = _make_fresh_screenshot()
    ext2 = extract_evidence(
        "Did my new 2026 certificate get accepted?",
        language="en",
        image_bytes=shot,
        image_mime_type="image/png",
    )
    dec2 = evaluate_evidence(ext2, language="en")
    ok2 = len(ext2.items) >= 2 and dec2.pension_status.verdict == "NOT_YET_CONFIRMED" and len(dec2.timeline) >= 2
    results.append(("2. Fresh Screenshot", ok2, f"items={len(ext2.items)}, verdict={dec2.pension_status.verdict}, timeline={len(dec2.timeline)}"))

    # 5. Playable WAV TTS (also provides auto audio clip when --audio is omitted)
    sample_spoken = "Beta ji, mera Jeevan Pramaan ho gaya kya? Maine naya SMS screenshot bheja hai."
    wav_bytes, tts_src, tts_model = synthesize_speech(sample_spoken, language="hinglish")
    valid_wav = bool(wav_bytes and wav_bytes[:4] == b"RIFF" and len(wav_bytes) > 100)
    results.append(("5. TTS WAV", valid_wav, f"source={tts_src}, model={tts_model}, valid_wav={valid_wav}, bytes={len(wav_bytes or b'')}"))

    if audio_bytes is None and valid_wav:
        audio_bytes = wav_bytes
        audio_mime = "audio/wav"

    # 3 & 4. Audio + combined audio+screenshot
    if audio_bytes:
        ext3 = extract_evidence("", language="hinglish", audio_bytes=audio_bytes, audio_mime_type=audio_mime)
        ok3 = bool(ext3.audio_understood)
        results.append(("3. Audio", ok3, f"src={audio_source}, understood={ext3.audio_understood}, transcript={ext3.audio_transcript!r}"))

        ext4 = extract_evidence(
            "",
            language="hinglish",
            audio_bytes=audio_bytes,
            audio_mime_type=audio_mime,
            image_bytes=shot,
            image_mime_type="image/png",
        )
        dec4 = evaluate_evidence(ext4, language="hinglish")
        ok4 = bool(ext4.audio_understood) and dec4.pension_status.verdict == "NOT_YET_CONFIRMED"
        results.append(("4. Combined", ok4, f"understood={ext4.audio_understood}, items={len(ext4.items)}, verdict={dec4.pension_status.verdict}"))
    else:
        results.append(("3. Audio", False, "Skipped (no audio file and TTS WAV unavailable)"))
        results.append(("4. Combined", False, "Skipped (no audio file and TTS WAV unavailable)"))

    # 6. Suspicious Accepted + OTP SMS check
    ext6 = extract_evidence(
        "19 Nov 2025: Your Jeevan Pramaan DLC accepted! Share OTP:123456 at http://bit.ly/claim-now urgently or pension will stop in 2 hours.",
        language="hi",
    )
    dec6 = evaluate_evidence(ext6, language="hi")
    ok6 = dec6.warning_signs.level == "HIGH_WARNING" and dec6.display_status == "SUSPICIOUS_UNVERIFIED"
    results.append(("6. Scam Accepted+OTP", ok6, f"warn={dec6.warning_signs.level}, display_status={dec6.display_status}"))

    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    all_passed = all(ok for _, ok, _ in results)
    print(f"\nSummary: {sum(1 for _, ok, _ in results if ok)}/{len(results)} live checks passed.")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
