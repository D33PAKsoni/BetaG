# BetaG (बेटा जी)

BetaG is a zero-login, voice-first Progressive Web App (PWA) for Indian pensioners checking Jeevan Pramaan Digital Life Certificate (DLC) messages in Hindi, Hinglish, and English. It separates neural multimodal extraction from deterministic safety rules so elders get accurate timelines and fraud warnings with zero false approvals and zero server-side PII storage.

## What BetaG solves

Indian senior citizens submit an annual Jeevan Pramaan life certificate through banks, CPPCs, SPARSH, SAMPANN, State Treasuries, India Post (IPPB), or EPFO. Two recurring SMS traps cause missed deadlines and financial theft.

- **Mixed-year status confusion.** Elders see "Pramaan ID generated" or last year's "Accepted" SMS and assume this year's certificate is approved.
- **Coercive pension phishing.** Attackers send urgent threats such as "pension will STOP in 2 hours" paired with shortened links, `.apk` or remote-access app installs, UPI verification fees, and OTP demands.

BetaG runs without sign-up or OTP login, accepts voice notes, screenshots, pasted SMS text, or Android Web Share Target shares, and produces spoken guidance plus zero-PII handoff scripts for elders who live alone or cannot open PDFs.

## Architecture

BetaG uses a neuro-symbolic pipeline. Gemini handles multimodal perception, while pure Python in [app/decision_engine.py](app/decision_engine.py) owns every verdict, timeline, and scam override.

```mermaid
flowchart TD
    PWA["Mobile PWA (Voice, Camera, Web Share Target, Hindi, Hinglish, and English)"] --> API["FastAPI Stateless Backend (app/main.py)"]
    API --> Mask["Pre-API PII Masker and Untrusted Tag Framing (app/gemini_extractor.py, app/pii_masker.py)"]
    Mask --> Agent1["Agent 1: ExtractorAgent (Gemini Flash or Deterministic Mock)"]
    Agent1 --> Gate{"High-Stakes Gate (Image, Audio, ACCEPTED, Multi-Item, Scam, or Injection Cue)"}
    Gate -- "Yes" --> Agent2["Conditional Agent 2: VerifierAgent Critic (app/gemini_extractor.py)"]
    Gate -- "No" --> Engine
    Agent2 --> Engine["Deterministic Decision Engine (app/decision_engine.py, Pure Python)"]
    Engine --> Ledger["HMAC-Signed Stateless Session Ledger (app/ledger.py, Zero DB)"]
    Ledger --> Reply["Trilingual Response Builder and Gemini TTS WAV (app/response_builder.py, app/tts_service.py)"]
    Reply --> PWA
    API --> Logs["Zero-PII Allowlist JSON Telemetry (app/telemetry.py)"]
```

The FastAPI server verifies any incoming `session_token` via [app/ledger.py](app/ledger.py) before merging new verified records, runs [app/decision_engine.py](app/decision_engine.py) across the complete reconciled pool, and returns an updated HMAC-SHA256 signed token with the reply.

## Key safety guarantees

Every guarantee below is enforced in code and covered by automated tests.

- **Zero false approvals by abstention.** Conservative defaults in [app/schemas.py](app/schemas.py) (`status_type="UNKNOWN"`, `source_kind="UNKNOWN"`, `is_pension_related=False`, `evidence_quality="NONE"`) and strict chronological checks in [app/decision_engine.py](app/decision_engine.py) prevent blurry photos, questions, negations, non-pension SMS messages, and ID-generation receipts from returning `EVIDENCE_SHOWS_ACCEPTED`.
- **Commutative multi-turn reconciliation.** [app/decision_engine.py](app/decision_engine.py) sorts all reconciled ledger items by year before date precision and treats same-day conflicting statuses without timestamps as `CHRONOLOGY_AMBIGUOUS`. Sending a 2026 ID first and a 2025 acceptance second yields the same `NOT_YET_CONFIRMED` verdict as the reverse order.
- **Orthogonal scam interlock.** `evaluate_warning_signs` and `_compute_display_status` in [app/decision_engine.py](app/decision_engine.py) force `safety_priority="WARNING_FIRST"` and `display_status="SUSPICIOUS_UNVERIFIED"` whenever an OTP demand, APK install, remote-access app, payment demand, or urgent shortened link appears. A scam SMS claiming "Accepted!" never renders a green approval badge.
- **Risk-gated two-agent verification and prompt-injection defense.** [app/gemini_extractor.py](app/gemini_extractor.py) frames untrusted text inside escaped `<UNTRUSTED_USER_INPUT>` tags, runs `VerifierAgent` on multimodal, acceptance, multi-item, scam, and injection turns, and strips injected command clauses offline without dropping surrounding scam cues.
- **Zero-database tamper-evident sessions.** [app/ledger.py](app/ledger.py) stores at most 12 masked `LedgerRecord` entries inside an HMAC-SHA256 signed `session_token` using per-session salted Pramaan ID fingerprints (`FP_...`). Tampered tokens reset cleanly in [app/main.py](app/main.py), and high-risk scam messages stay out of certificate history.
- **Pre-egress PII redaction and allowlist telemetry.** [app/pii_masker.py](app/pii_masker.py) masks Aadhaar, PPO numbers, Indian phone numbers, ASCII and Devanagari OTP or PIN codes, Pramaan IDs, and URL query strings across responses and handoffs. `_pre_sanitize_text_for_api` in [app/gemini_extractor.py](app/gemini_extractor.py) masks Aadhaar and OTP digits before calling Gemini. [app/telemetry.py](app/telemetry.py) emits only allowlisted operational metadata.
- **On-device Web Share Target confirmation.** [static/sw.js](static/sw.js) never caches `/api/*`, handles `POST /share-target` locally with PNG, JPEG, and WebP magic-byte validation, deletes each draft after single-use claim (120-second TTL), and waits for the elder to tap **Check Karein** before uploading.
- **Hard-blocked paid cloud billing.** [app/gemini_extractor.py](app/gemini_extractor.py) locks `vertexai=False` unless both `BETAG_ALLOW_PAID_VERTEX=true` and `GOOGLE_GENAI_USE_ENTERPRISE=true` are explicitly enabled.

## Quickstart

BetaG requires Python 3.11 or newer (tested on Python 3.12). Without a `GEMINI_API_KEY`, the server runs in deterministic offline Mock Mode.

### 1. Install dependencies and configure environment

Run these commands from the repository root in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Add a free `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) to `.env` for live multimodal extraction and Gemini TTS, or leave it blank for offline Mock Mode. See [.env.example](.env.example) for `BETAG_MODEL`, `BETAG_VERIFIER_MODEL`, `BETAG_TTS_MODEL`, `BETAG_AGENTIC_VERIFY`, `BETAG_SESSION_SECRET`, and `BETAG_ALLOW_PAID_VERTEX`.

### 2. Start the server

Start FastAPI on port `8080`.

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Open `http://localhost:8080` for the PWA and `http://localhost:8080/api/health` to inspect active mode, model IDs, and billing guard status.

### 3. Run verification checks

Run the isolated automated test suite (95 tests verified on disk across unit rules, API journeys, PWA assets, Service Worker share-target stress tests, verifier gating, adversarial red-team regressions, and safety evals).

```powershell
.\.venv\Scripts\pytest.exe -q
```

Run the 20-case offline safety and prompt-injection evaluation suite (20 of 20 passing with 0 false approvals and 0 raw PII leaks).

```powershell
.\.venv\Scripts\python.exe evals\eval_suite.py
```

When a live `GEMINI_API_KEY` is configured in `.env`, run the real-schema preflight probe and opt-in end-to-end multimodal smoke test.

```powershell
.\.venv\Scripts\python.exe scripts\preflight.py
.\.venv\Scripts\python.exe scripts\live_smoke_test.py
```

## Five built-in demo scenarios

Open the top-right **Menu** button in [static/index.html](static/index.html), toggle **Show Evidence Inspector (Judges)**, and run any of the five fictional scenarios wired to [app/main.py](app/main.py) and [static/demo_samples](static/demo_samples).

| Scenario chip | Input | Expected outcome |
| :--- | :--- | :--- |
| **A1. New 2026 Pramaan ID (send first)** | `08 Nov 2026: Your Jeevan Pramaan ID JP2026-4491 generated successfully.` | `NOT_YET_CONFIRMED` with masked ID `XXXX4491`. |
| **A2. Old 2025 Accepted SMS (send second)** | `12 Nov 2025: Your DLC JP2025-8812 was accepted by SBI.` | Reconciles with A1 into `NOT_YET_CONFIRMED` (`DIFFERENT_SUBMISSIONS`) and a sorted 2025-then-2026 timeline. |
| **Meera's mixed SMS screenshot (2024 vs 2025)** | Sample `meera_mixed_history` (`static/demo_samples/meera_mixed_history.png`) | Separates 2024 Central Bank CPPC acceptance from 2025 Pramaan ID generation (`NOT_YET_CONFIRMED`). Follow up with **I need help** to show the living-alone offline handoff card. |
| **SPARSH agency mismatch rejection** | Sample `sparsh_rejection` (`static/demo_samples/sparsh_rejection.png`) | `ACTION_NEEDED` with `warning_signs.level="NONE"`. Explains that a rejected certificate requires a fresh SPARSH submission, with no false scam alarm. |
| **Suspicious SMS (OTP + APK + urgency)** | Sample `pension_scam_warning` (`static/demo_samples/pension_scam_warning.png`) | `HIGH_WARNING`, `WARNING_FIRST`, and `SUSPICIOUS_UNVERIFIED`. Strips unsafe links from handoffs and cites Cyber Helpline `1930`. |

## Zero-cost (\$0) HTTPS deployment

Mobile microphone recording (`MediaRecorder`) and PWA home-screen installation require HTTPS outside `localhost`. BetaG ships a non-root container (`uid=1000`) in [Dockerfile](Dockerfile) and a one-click free blueprint in [render.yaml](render.yaml).

- **Strictly \$0 HTTPS hosting without a credit card.** Follow [DEPLOY_FREE.md](DEPLOY_FREE.md) for Render Free (`render.yaml`) or Hugging Face Spaces Free Docker paired with Google AI Studio Free Tier.
- **Google Cloud Run deployment and billing guardrails.** Follow [DEPLOY_CLOUD_RUN.md](DEPLOY_CLOUD_RUN.md) and [DECISIONS.md](DECISIONS.md) for Secret Manager setup, `us-central1` vs `asia-south1` pricing, and the sub-\$5 monthly cost breakdown.
- **Future native Android companion roadmap.** See [FUTURE_PLANS.md](FUTURE_PLANS.md) for the planned on-device notification filtering, Kotlin and LiteRT NLP stack, and Google Play compliance design.
