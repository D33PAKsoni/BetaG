# Architecture & Design Decisions (DECISIONS.md)

This document records the major architectural, AI safety, privacy, and cost decisions in **BetaG (बेटा जी)** along with their trade-offs.

---

## ADR-01: 2-Agent Extractor/Verifier + Deterministic Safety Engine (vs Monolithic LLM or Full ADK Runtime)

- **Decision:** Use a two-stage multimodal Gemini extraction pipeline (**Agent 1 `ExtractorAgent`** -> **Orchestrator Gate** -> **Agent 2 `VerifierAgent` critic**) feeding a **pure-Python deterministic decision engine** (`app/decision_engine.py`) and guardrailed response builder (`app/response_builder.py`).
- **Why not a monolithic LLM?** Direct LLM verdict generation risks hallucinated approvals ("Your pension looks accepted!"), inconsistent Hindi/Hinglish negation handling, and prompt-injection bypasses. Separating *perception* (LLM JSON extraction) from *judgment* (deterministic rules) lets us enforce hard invariants such as **zero false approvals** and **warning-first display override**.
- **Why not Agent Development Kit (ADK) / Agent Runtime?** BetaG does not execute autonomous multi-step external tools, API mutations, or actions on behalf of the elder (human approval is required for every real-world step). A lightweight, deterministic FastAPI orchestration loop has lower cold-start latency, zero always-on runtime cost, and straightforward unit/eval testability.
- **Trade-off:** Adding new pension edge cases requires updating deterministic rules in `app/decision_engine.py`, which takes slightly more engineering effort than editing a prompt — in exchange for auditable, repeatable safety guarantees.

---

## ADR-02: Stateless HMAC-Signed Ephemeral Ledger (vs Firestore or Cloud SQL)

- **Decision:** Store zero conversation history, screenshots, audio clips, or PII on the server. Multi-turn evidence travels inside an **HMAC-SHA256–signed `session_token`** (`app/ledger.py`), bounded to 12 masked records with salted Pramaan ID fingerprints.
- **Why not Firestore or Cloud SQL?**
  - **Elder privacy & compliance:** Sensitive pension SMS messages often contain Aadhaar numbers, PPO numbers, phone numbers, or OTPs. Not persisting user data at rest eliminates breach blast radius and data-retention liabilities.
  - **Cost:** Zero database reads/writes, zero idle Cloud SQL hourly charges (which would immediately exceed a \$5/month budget).
- **Trade-off:** Conversation state clears if the elder refreshes or taps "New chat" — acceptable because pension SMS verification is a short single-session workflow, and multi-instance Cloud Run scaling works cleanly as long as revisions share `BETAG_SESSION_SECRET` via Secret Manager.

---

## ADR-03: Zero-Login Access (vs Firebase Authentication)

- **Decision:** No account creation, OTP sign-in, or password wall.
- **Rationale:** Asking an anxious Indian senior citizen to register or verify an OTP before checking whether an SMS is an OTP scam creates massive friction and teaches the exact behavior scammers exploit. Because zero user data is stored server-side, user accounts are unnecessary.
- **Trade-off:** Per-user abuse prevention relies on request size caps (`MAX_PROMPT_MESSAGE_CHARS=4000`, `MAX_IMAGE_BYTES=8MB`, `MAX_AUDIO_BYTES=10MB`), Cloud Run concurrency/max-instance caps, and Free Tier API rate limits rather than per-account quotas.

---

## ADR-04: Flash-Class Gemini on AI Studio Free Tier + Hard Paid-Vertex Guardrail

- **Decision:** Default to low-cost Flash/Lite-class Gemini models (`gemini-helium` / `gemini-3.5-flash-lite`) via Google AI Studio Free Tier (`GEMINI_API_KEY`, `vertexai=False`). Paid Vertex AI (`GOOGLE_GENAI_USE_ENTERPRISE=true`) is **hard-blocked** unless `BETAG_ALLOW_PAID_VERTEX=true` is explicitly set.
- **Quota-Smart Agent 2 Gating:** `should_run_verifier_agent()` invokes Agent 2 only on high-stakes turns (image attached, audio attached, `ACCEPTED` claim, multi-item/ambiguous timeline, scam/URL cue, or prompt-injection cue), skipping trivial chat turns to preserve Free Tier RPM/RPD quota. If Agent 2 hits a `429` rate limit or timeout, BetaG gracefully falls back to Agent 1 + deterministic `decision_engine.py` instead of returning HTTP 503.
- **Trade-off:** Google AI Studio Free Tier may use submitted prompts for product improvement under Google's free-tier terms. BetaG mitigates this via **pre-API masking** of 12-digit Aadhaar numbers and explicit OTP/PIN digits in text (`_pre_sanitize_text_for_api`), an explicit privacy notice in the UI, and a 1-flag switch to Vertex AI Enterprise (`BETAG_ALLOW_PAID_VERTEX=true` + `GOOGLE_GENAI_USE_ENTERPRISE=true`) for zero-data-retention enterprise deployments.

---

## ADR-05: Defense-in-Depth Against Prompt Injection & PII Exfiltration

- **Decision:** Enforce 5 independent security layers so no single LLM slip can compromise an elder:
  1. **Input bounds & `<UNTRUSTED_USER_INPUT>` framing:** Messages capped at 4,000 chars; embedded closing tags escaped (`[tag-removed]`); both system prompts explicitly instruct models to treat text/OCR/audio as untrusted data.
  2. **Adversarial Verifier Gate:** `has_prompt_injection_cue()` forces Agent 2 (`VerifierAgent`) to audit any injection attempt with a dedicated prompt-injection check, even if Agent 1 tried to return an empty or benign draft.
  3. **Offline Parser Hardening:** `_parse_text_conservatively()` strips injected clauses while preserving surrounding scam cues (OTP/APK/payment/URLs) and blocks `ACCEPTED` whenever injection directives appear.
  4. **Deterministic Status/Warning Separation:** `decision_engine.py` forces `display_status="SUSPICIOUS_UNVERIFIED"` and `safety_priority="WARNING_FIRST"` whenever any `HIGH_WARNING` signal exists — even if a scam SMS says "Accepted!".
  5. **Strict Output Redaction & Zero-PII Telemetry:** `pii_masker.py` masks Aadhaar, PPO, phone, OTP/PIN (ASCII + Devanagari), Pramaan ID, and URL query strings across responses and handoffs; `app/telemetry.py` enforces a strict non-PII allowlist for structured Cloud Logging JSON.

---

## ADR-06: Hosting, Region & Monthly Cost Estimate (Under \$5 Cap)

- **Decision:** Support two verified deployment profiles from the same non-root `Dockerfile`:
  1. **Zero-Cost Demo Path (\$0.00/mo):** Render Free (`render.yaml`) or Hugging Face Spaces Free Docker + Google AI Studio Free Tier (`GEMINI_API_KEY`). No credit card required.
  2. **Google Cloud Run Path (\$0.00–\$2.50/mo, strictly <\$5 cap):** Container scales to zero (`min-instances=0`, `max-instances=2`, `512Mi` RAM), secrets in Secret Manager, structured logs to Cloud Logging.
- **Region trade-off (Cloud Run):**
  - `us-central1` (Tier-1): Qualifies for Cloud Run's Always-Free compute quota (2M requests/mo, 180k vCPU-sec, 360k GiB-sec), keeping low-traffic demos at **~\$0/month**.
  - `asia-south1` (Mumbai, Tier-2): Lower latency for Indian mobile users, but compute bills from request #1 (still typically **<\$1–\$2/month** at hackathon/pilot volume with `min-instances=0`, `max-instances=2`).

### Estimated Monthly Cost Breakdown (Demo / Early Pilot: ~5,000 chats/month)

| Service | Zero-Cost Path (Render/HF + AI Studio) | Google Cloud Run Path (`us-central1` / `asia-south1`) | Notes |
| :--- | :---: | :---: | :--- |
| **App Hosting** | \$0.00 | \$0.00 (`us-central1`) / ~\$0.50–\$1.50 (`asia-south1`) | Scales to zero (`min-instances=0`), 512 MiB RAM |
| **Gemini Inference & TTS** | \$0.00 | \$0.00 (AI Studio Free) or ~\$0.30–\$1.00 (Vertex Flash-Lite) | Quota-smart Agent 2 gating halves API calls on simple turns |
| **Database** | \$0.00 | \$0.00 | None needed (stateless HMAC-signed ledger) |
| **Secret Manager** | \$0.00 | \$0.00–\$0.12 | 2 secrets (`betag-gemini-key`, `betag-session-secret`); 6 active versions free tier |
| **Artifact Registry** | \$0.00 | \$0.00 | Single slim Python image (~180 MB < 0.5 GB free tier) |
| **Cloud Logging / Monitoring** | \$0.00 | \$0.00 | Zero-PII compact JSON logs well under 50 GiB/mo free ingestion |
| **Total Estimated / Month** | **\$0.00** | **\$0.00 – \$2.62** | Safely under the **\$5.00/month** hard cap |
