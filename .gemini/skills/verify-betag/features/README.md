# BetaG verification map

This directory is the maintained source for verifying the user-facing behavior of BetaG (बेटा जी). Read this index before driving the app, then follow the matching feature file as your literal recipe.

## Baseline preconditions

- Launch BetaG at `http://127.0.0.1:18080` with `BETAG_MODE=mock` using `e:\BetaG\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 18080`.
- Run the Doctor check from [`../SKILL.md`](../SKILL.md) and confirm `status: ok`, `version: 0.4.0`, `mode: mock`, `SampleCount: 3`, HTTP `200` on `/manifest.webmanifest` and `/sw.js`, and that port `18080` is owned by your verification PID.
- Confirm the browser opens a fresh session at `http://127.0.0.1:18080` with the Welcome Hero visible and zero console or uncaught page errors.
- Never drive an instance running on port `8080` or any server not started by this verification run.

## Driving conventions

- Start every feature recipe from a clean chat state (fresh page load or clicking `#menu-btn` then `#new-chat-btn`).
- Prefer stable IDs, ARIA labels, roles, and `data-*` attributes (`#menu-btn`, `#inspector-toggle`, `.demo-chip[data-sample="..."]`, `button.lang-btn[data-lang="hi"]`) over fragile DOM coordinates.
- Treat demo chip `data-text` and `data-sample` values as literal.
- Keep `BETAG_MODE=mock` for repeatable, zero-cost, offline verification unless explicitly testing live Gemini extraction with a configured `GEMINI_API_KEY`.
- Clean up only your spawned PID/daemon after capturing evidence, and never delete the proof directory during cleanup.

## Proof and skip reporting

- Capture both the user action taken and the resulting rendered state, not just an unannotated screenshot.
- UI proof includes a full-context screenshot showing the BetaG header (`BetaG बेटा जी`) plus the target widget (timeline comparison strip, crimson scam alarm, expanded pipeline trace, or Devanagari hero/cards) and a recorded browser console/page error count (`0` expected).
- API/Doctor proof includes the `GET /api/health` JSON response proving `mode: "mock"` and `billing_guard: "free_tier_ai_studio_default"`.
- Record the feature file name and entry point used alongside every saved artifact.
- If a path is blocked or fails a precondition, report the exact attempted action and unmet precondition — never weaken assertions to make a journey pass.
- Do not claim an unexercised entry point (such as Android native Web Share Target OS intent) was verified via a different path.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior. It then uses exactly four H2 sections in this order:

1. `Sub-features` lists short IDs with one line for each user-visible behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with the browser subagent` starts with `Preconditions:` and uses labeled bullets pairing each action with an exact selector/command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

## Features

- [Multi-turn reconciliation & timeline](./multiturn-reconciliation.md) covers A1/A2 cross-turn reconciliation, Meera's mixed-year screenshot, SPARSH rejection, and the year-by-year timeline comparison strip.
- [Orthogonal scam interlock](./scam-interlock.md) covers high-risk pension phishing detection, crimson alarm strip, bold action shield, and suppression of green approval badges.
- [Judge Evidence Inspector & pipeline trace](./judge-inspector.md) covers toggling Judge Mode, inspecting the 3-stage Neuro-Symbolic Pipeline Trace, HMAC Zero-PII badge, and masked JSON audit blocks.
- [PWA install, trilingual UI & zero-PII handoff](./pwa-and-handoff.md) covers Welcome Hero quick-start tiles, Hindi/Hinglish/EN switching, PWA install guide modal, Office vs. Family handoff tabs, and client-side PII sanitization.
