# Zero-Cost ($0) HTTPS Deployment Guide for BetaG PWA

Because BetaG is now an installable **Progressive Web App (PWA)** with **voice-note recording (`MediaRecorder`)**, phones require an **`https://`** URL when accessed outside `localhost`.

Now that hackathon GCP credits have expired, this setup keeps **both AI calls and HTTPS hosting at strictly $0** with **zero risk of billing your account**:

---

## 1. Zero-Cost AI Key (Google AI Studio Free Tier — $0)

1. Open [Google AI Studio](https://aistudio.google.com/apikey) and create an API key in a project **without** a linked Cloud Billing account (Plan: **Free**).
   - With no billing account linked, Google enforces the Free Tier cap (`429` if exceeded) and **can never charge you**.
2. BetaG's backend (`app/gemini_extractor.py`) also enforces `vertexai=False` and `BETAG_ALLOW_PAID_VERTEX=false` by default, so paid Google Cloud Vertex AI endpoints are **hard-blocked** even if GCP variables exist.
3. BetaG uses a **Quota-Smart 2-Agent Pipeline**:
   - **Agent 1 (`ExtractorAgent`)** extracts structured JSON.
   - **Agent 2 (`VerifierAgent`)** runs **only** on screenshots, voice notes, `ACCEPTED` claims, multi-date histories, or URL/scam signals—giving multi-agent verification while conserving Free Tier RPM/RPD limits.

> **Privacy Reminder (Free Tier AI Studio):** Google AI Studio's free tier may review prompts to improve models. BetaG automatically masks 12-digit Aadhaar numbers and explicit OTP/PIN codes in text before calling the API, never caches `/api/*` data in the PWA Service Worker, and reminds elders never to share real OTPs/PINs.

---

## 2. Recommended $0 HTTPS Hosting (No Credit Card Required)

### Option A: Render Free Web Service (1-Click via `render.yaml`)
Render's Free plan requires **no credit card** and gives a permanent `https://<your-app>.onrender.com` URL that supports Android/iOS PWA installation and microphone access:

1. Push this repository to GitHub (ensure `.env` is **not** committed).
2. Sign in to [Render](https://dashboard.render.com/) -> **New +** -> **Blueprint**.
3. Select your repository — Render automatically detects `render.yaml` (`plan: free`, `BETAG_ALLOW_PAID_VERTEX=false`, auto-generated `BETAG_SESSION_SECRET`).
4. Paste your free `GEMINI_API_KEY` when prompted and click **Apply**.
5. Open your `https://*.onrender.com` link on an elder's phone and tap **"App Rakhein / Install App"**!
   *(Note: Render free containers sleep after 15 minutes of inactivity and take ~30s to wake on the first open.)*

### Option B: Hugging Face Spaces Free Docker (Always-Free `cpu-basic`, 16 GB RAM, No Card)
1. Create a free Space at [huggingface.co/new-space](https://huggingface.co/new-space) -> choose **Docker** SDK (`Blank`) -> **Free `cpu-basic`**.
2. In the Space's `README.md` YAML header, add `app_port: 8080`.
3. In **Settings -> Variables and secrets**, add:
   - Secret `GEMINI_API_KEY` = your Google AI Studio Free Tier key
   - Secret `BETAG_SESSION_SECRET` = any random 32-character string
   - Variable `BETAG_MODEL` = `gemini-helium` (or `gemini-3.5-flash-lite`)
4. Push this repo (`Dockerfile` is already configured for `uid=1000` non-root execution). Your PWA will be live at `https://<username>-<space>.hf.space`.
