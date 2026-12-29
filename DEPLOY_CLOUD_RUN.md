# Cloud Run Deployment Guide (Preparation Only — Paid Billing Caution)

> **IMPORTANT — Hackathon Credits Expired ($0 Alternative Recommended):**
> - **Vertex AI (`GOOGLE_GENAI_USE_ENTERPRISE=true`) has NO Always-Free tier** and bills from token #1. BetaG now blocks paid Vertex AI by default (`BETAG_ALLOW_PAID_VERTEX=false`) and uses the **$0 Google AI Studio Free Tier** (`GEMINI_API_KEY`) instead.
> - Even on Cloud Run, `asia-south1` is a **Tier-2 region** (not covered by Cloud Run's Always-Free compute tier, which applies only to Tier-1 US regions such as `us-central1` with an active billing card, plus Artifact Registry >0.5 GB or Secret Manager can incur small charges).
> - **To guarantee $0 with NO credit card required**, follow **[DEPLOY_FREE.md](DEPLOY_FREE.md)** using `render.yaml` (Render Free) or Hugging Face Spaces Docker instead.

Deploying BetaG to Google Cloud Run gives you an **HTTPS URL** so microphone recording (`MediaRecorder`) works reliably on physical Android/iOS phones during the hackathon demo.

## Prerequisites
- Authorised Google Cloud project with billing enabled.
- `gcloud` CLI installed and authenticated (`gcloud auth login`).
- Cloud Run Admin API & Cloud Build API enabled:
  ```bash
  gcloud services enable run.googleapis.com cloudbuild.googleapis.com
  ```

## Recommended Environment Variables (Use Secret Manager for Keys!)
- `GEMINI_API_KEY`: Stored in **Secret Manager** and injected via `--set-secrets` (never committed to source or baked into the Docker image).
- `BETAG_MODEL`: Verified model ID from `scripts/preflight.py` (e.g., `gemini-helium`).
- `BETAG_TTS_MODEL`: Verified TTS model ID (e.g., `gemini-3.8-flash-lite-tts`).
- `BETAG_SESSION_SECRET`: Strong random string in Secret Manager so multi-instance Cloud Run revisions share HMAC signing keys for the ephemeral session ledger.
- Or, to use **Gemini Enterprise Agent Platform (Vertex AI)** instead of an AI Studio key: set `GOOGLE_GENAI_USE_ENTERPRISE=true`, `GOOGLE_CLOUD_PROJECT=<PROJECT>`, `GOOGLE_CLOUD_LOCATION=global` and grant `roles/aiplatform.user` to the Cloud Run runtime service account.

## Example Deploy Command (DO NOT RUN until authorised)
```bash
gcloud run deploy betag \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars "BETAG_MODEL=gemini-helium,BETAG_TTS_MODEL=gemini-3.8-flash-lite-tts" \
  --set-secrets "GEMINI_API_KEY=betag-gemini-key:latest,BETAG_SESSION_SECRET=betag-session-secret:latest"
```

## Health Check & Verification
- `GET /api/health` returns `{status: "ok", version: "0.4.0", mode, model, tts_mode, tts_model}`.
- Confirm container listens on `0.0.0.0:$PORT` (default `8080`, configured in `Dockerfile`).
