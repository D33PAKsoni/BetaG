---
name: verify-betag
description: "End-to-end live verification skill for BetaG (बेटा जी) — India's voice-first Jeevan Pramaan pension PWA (static/index.html, static/app.js, static/sw.js) and stateless FastAPI backend (app/main.py). Use when proving UI journeys, multi-turn timeline reconciliation, scam interlocks, Judge Evidence Inspector traces, trilingual rendering, or PWA/handoff flows against a real running instance."
---

# Verify BetaG (`verify-betag`)

Use this skill to launch an isolated local instance of BetaG, run a read-only doctor check, drive the real Progressive Web App (PWA) the way an elder or hackathon judge uses it, capture durable proof artifacts, and tear down only the process you started.

## Surface & Isolation

- **Primary surface:** Mobile-first PWA served at `/` (`static/index.html`, `static/app.js`, `static/styles.css`, `static/manifest.webmanifest`, `static/sw.js`) backed by FastAPI (`app/main.py`).
- **Secondary surface:** Stateless HTTP endpoints (`GET /api/health`, `POST /api/chat`, `POST /api/tts`, `POST /api/reset`, `GET /manifest.webmanifest`, `GET /sw.js`, `POST /share-target`).
- **Isolation:** BetaG is completely stateless (zero database, zero server-side conversation storage; multi-turn state travels inside an HMAC-SHA256 `session_token`). Run verification on isolated port **`18080`** (leaving default port `8080` untouched) with **`BETAG_MODE=mock`** so verification makes zero external Gemini API calls and burns zero free-tier quota.
- **No double-driving:** Never drive a user's existing `:8080` dev server. Always start your own `:18080` instance and kill only its PID/task on cleanup.

## Launch

Start BetaG on `127.0.0.1:18080` in deterministic offline Mock Mode using the repo's virtual environment (`e:\BetaG\.venv\Scripts\python.exe`). No database migrations or seed scripts are required; the 3 fictional PNG demo samples live in `static/demo_samples/` and are loaded automatically.

### Agent background daemon launch (recommended)

Invoke `run_command` with `IsDaemon: true` and `WaitMsBeforeAsync: 2000` (record the returned `TaskId` for cleanup):

```powershell
$env:BETAG_MODE = "mock"
& "e:\BetaG\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 18080
```

### Standalone PowerShell launch (records exact PID)

```powershell
$env:BETAG_MODE = "mock"
$proc = Start-Process -FilePath "e:\BetaG\.venv\Scripts\python.exe" `
  -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18080" `
  -WorkingDirectory "e:\BetaG" -PassThru
$proc.Id | Set-Content "$env:TEMP\betag-verify-18080.pid"
```

### Readiness gate

Do not drive the UI until `GET http://127.0.0.1:18080/api/health` returns HTTP `200` with `"status": "ok"`, `"mode": "mock"`, `"version": "0.4.0"`, and all 3 demo sample entries (`meera_mixed_history`, `sparsh_rejection`, `pension_scam_warning`).

## Doctor

Run this single read-only check before driving any journey (or immediately if anything looks wrong):

```powershell
$health = Invoke-RestMethod -Uri "http://127.0.0.1:18080/api/health" -Method Get -TimeoutSec 5
$manifest = Invoke-WebRequest -Uri "http://127.0.0.1:18080/manifest.webmanifest" -UseBasicParsing -TimeoutSec 5
$sw = Invoke-WebRequest -Uri "http://127.0.0.1:18080/sw.js" -UseBasicParsing -TimeoutSec 5
$listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 18080 -State Listen -ErrorAction SilentlyContinue
[PSCustomObject]@{
  Status        = $health.status
  Version       = $health.version
  Mode          = $health.mode
  BillingGuard  = $health.billing_guard
  SampleCount   = $health.samples.Count
  ManifestCode  = $manifest.StatusCode
  ManifestType  = $manifest.Headers["Content-Type"]
  SwCode        = $sw.StatusCode
  SwScopeHeader = $sw.Headers["Service-Worker-Allowed"]
  OwningPid     = ($listener | Select-Object -First 1 -ExpandProperty OwningProcess)
} | Format-List
```

Healthy expectations:
- `Status: ok`, `Version: 0.4.0`, `Mode: mock`, `BillingGuard: free_tier_ai_studio_default`, `SampleCount: 3`
- `ManifestCode: 200` (`application/manifest+json`), `SwCode: 200` (`Service-Worker-Allowed: /`)
- `OwningPid` matches the process you launched.

## Drive

Drive the live PWA at `http://127.0.0.1:18080` with the `browser` subagent (preferred for real visual UI, layout, font rendering, and console-error verification) or Playwright against `http://127.0.0.1:18080`.

### Verified Stable Handles (from `static/index.html` and `static/app.js`)

| Area | Control / Element | Selector / Accessible Handle |
| :--- | :--- | :--- |
| Top Bar | Language switcher | `button.lang-btn[data-lang="hinglish"]`, `button.lang-btn[data-lang="hi"]`, `button.lang-btn[data-lang="en"]` inside `[role="group"][aria-label="Language"]` |
| Top Bar | Options & Judge Menu | `#menu-btn` (`aria-label="Menu"`, `aria-controls="options-drawer"`) |
| Top Bar | Server status indicator | `#runtime-dot` |
| Drawer | Options drawer container | `#options-drawer` (`aria-label="Options and fictional demo scenarios"`) |
| Drawer | Evidence Inspector toggle | `#inspector-toggle` (label `#lbl-inspector-toggle`: `Show Evidence Inspector (Judges)`) |
| Drawer | Auto-speak toggle | `#auto-speak-toggle` (label `#lbl-auto-speak`: `Auto-speak replies`) |
| Drawer | Reset conversation | `#new-chat-btn` (`New chat`) |
| Drawer | Install App button | `#drawer-install-btn` (`Install App` / `App Rakhein`) |
| Drawer | Server mode text | `#mode-status-text` (`Mock Mode · Browser voice fallback`) |
| Demo Chips | A1 (2026 Pramaan ID) | `.demo-chip[data-text^="08 Nov 2026"]` |
| Demo Chips | A2 (2025 Accepted SMS) | `.demo-chip[data-text^="12 Nov 2025"]` |
| Demo Chips | Meera mixed SMS screenshot | `.demo-chip[data-sample="meera_mixed_history"]` |
| Demo Chips | SPARSH rejection screenshot | `.demo-chip[data-sample="sparsh_rejection"]` |
| Demo Chips | Suspicious scam SMS | `.demo-chip[data-sample="pension_scam_warning"]` |
| Welcome Hero | Hero card & tiles | `.welcome-hero`, `.hero-title`, `.hero-tile-voice`, `.hero-tile-photo`, `.hero-tile-demo`, `.hero-trust-hint` |
| Composer | Text input & send | `#chat-form`, `#message-input` (`aria-label="Type your pension question or paste an SMS"`), `#send-btn` (`aria-label="Send"`), `#mic-btn` (`aria-label="Record voice note"`), `#image-input` |
| Share Target | Shared draft confirmation bar | `#shared-draft-bar`, `#shared-pii-note[role="alert"]`, `#shared-confirm-btn`, `#shared-discard-btn` |
| Assistant Card | Verdict status badges | `.status-badge.badge-NOT_YET_CONFIRMED`, `.badge-SUSPICIOUS_UNVERIFIED`, `.badge-ACTION_NEEDED`, `.badge-EVIDENCE_SHOWS_ACCEPTED`, `.badge-NEED_MORE_INFO` |
| Timeline | Year-by-year comparison | `.evidence-timeline`, `.tl-compare-strip`, `.tl-year-chip`, `.tl-linkage-pill`, `.tl-item`, `.tl-year-pill` |
| Scam Alarm | Crimson scam interlock UI | `.msg-assistant-scam`, `.scam-alarm-strip[role="alert"]`, `.scam-alarm-title`, `.warning-banner`, `.scam-action-shield` |
| Judge Trace | Pipeline & HMAC inspector | `.judge-trust-pill`, `details.inspector`, `.pipeline-trace`, `.pipe-step`, `.pipe-hmac-bar`, `.pipe-hmac-sig` |
| Handoff Card | Office & Family tabs | `.handoff-card`, `.handoff-tab`, `.office-script-box`, `.handoff-preview`, `.handoff-safe-note`, `.ho-btn` |
| PWA Install | Banner & manual guide modal | `#pwa-install-bar`, `#pwa-install-btn`, `#pwa-dismiss-btn`, `#pwa-guide-modal[role="dialog"]`, `#pwa-guide-steps`, `#pwa-guide-close-btn` |
| Quick Replies | Follow-up action pills | `.quick-replies .qr-btn` |
| Toast | Status snackbar & retry | `#status-toast[role="status"]`, `#toast-text`, `#toast-retry-btn` |

### Feature Recipes

Read [`features/README.md`](./features/README.md) first, then follow the recipe for each target journey:

1. [Multi-Turn Reconciliation & Timeline](./features/multiturn-reconciliation.md)
2. [Orthogonal Scam Interlock](./features/scam-interlock.md)
3. [Judge Evidence Inspector & Pipeline Trace](./features/judge-inspector.md)
4. [PWA Install, Trilingual UI & Zero-PII Handoff](./features/pwa-and-handoff.md)

## Evidence

Store all verification proof outside the repository working tree (e.g., `<Artifact Directory Path>/scratch/verify_evidence/`) so proof survives teardown without dirtying `git status`.

### Proof Standards

- **Exercise the real user path:** Click real UI controls (`#menu-btn`, `#inspector-toggle`, `.demo-chip`, `.lang-btn`, `.handoff-tab`, `#pwa-install-btn`) — never mutate `sessionState` in DevTools or call internal helpers directly.
- **Capture action and resulting state:** Save screenshots showing the rendered verdict badge, timeline comparison strip, scam alarm strip, expanded pipeline trace, or Devanagari UI alongside `/api/health` output and browser console/page error counts (must be `0`).
- **Verify side effects & mock boundary:** Confirm `BETAG_MODE=mock` actually skips external AI API calls by observing `"mode": "mock"` in `GET /api/health`, `Mock Mode · Browser voice fallback` in `#mode-status-text`, and `MOCK MODE` in `.pipeline-header`. Confirm HMAC signing by checking `.pipe-hmac-sig` (`sig:...`) and zero raw PII leakage in `.handoff-preview` and `.msg-user`.
- **Browser host verification:** Only cite screenshots and visited origins confirmed by the browser harness / host facts.

## Cleanup

Tear down ONLY the uvicorn process launched by this verification run. **Never** run `Stop-Process -Name python` or `taskkill /IM python.exe`.

### If started via agent `run_command` (`IsDaemon: true`)

Call `manage_task` with `Action: "kill"` and the exact `TaskId` returned by `run_command`.

### If started via standalone PowerShell (`Start-Process -PassThru`)

```powershell
$pidFile = "$env:TEMP\betag-verify-18080.pid"
if (Test-Path $pidFile) {
  $targetPid = [int](Get-Content $pidFile)
  Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue
  Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}
```

### Post-cleanup confirmation

Verify port `18080` is no longer listening AND that all saved proof files still exist in your evidence directory:

```powershell
$stillUp = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 18080 -State Listen -ErrorAction SilentlyContinue
if ($stillUp) { Write-Error "Port 18080 still occupied by PID $($stillUp.OwningProcess)" } else { "Port 18080 clean" }
Get-ChildItem "<evidence-dir>" | Select-Object Name, Length, LastWriteTime
```

## Maintenance

Use `/maintain-verification-skill` whenever routes, demo chips, verdict badges, or CSS/ARIA selectors change in `static/index.html`, `static/app.js`, or `app/main.py` so the feature map stays synchronized with the app.
