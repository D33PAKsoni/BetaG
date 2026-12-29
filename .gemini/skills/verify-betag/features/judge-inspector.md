# Judge Evidence Inspector & pipeline trace

The Judge Evidence Inspector reveals BetaG's transparent neuro-symbolic verification pipeline under every assistant card — showing the compact trust pill, a 3-stage pipeline trace (`Extractor` -> `Verifier Critic` -> `Deterministic Engine`), the `HMAC-Signed Zero-PII Ledger` signature badge, and raw masked JSON audit blocks.

## Sub-features

- `inspector-toggle-visibility` hides `.judge-trust-pill` and `details.inspector` by default for elders and reveals them immediately on both existing and future cards when `#inspector-toggle` is checked.
- `inspector-trust-pill` renders `.judge-trust-pill` with verifier status chip (`Deterministic · Mock` in Mock Mode; `2-Agent · PASSED` / `CORRECTED` / `SKIPPED` in Live Gemini mode), `HMAC · Zero-PII` chip, and reconciled ledger item count chip.
- `inspector-pipeline-trace` expands `details.inspector` to display `.pipeline-trace` with 3 numbered `.pipe-step` rows (`1`, `2`, `3`) and `RULE-LOCKED` verdict/linkage/ledger summary.
- `inspector-hmac-badge` renders `.pipe-hmac-bar` with `HMAC-Signed Zero-PII Ledger` and `.pipe-hmac-sig` showing the last 10 characters of the signed token (`sig:...`).
- `inspector-json-sections` displays structured JSON `<pre>` blocks for `Agentic Multi-Layer Verification`, `Reconciled Status Decision`, `Warning Signs Finding`, and `Current Turn Masked Evidence`.

## How to get to it (user POV)

- Click the top-right **Menu** button (`#menu-btn`), check `#inspector-toggle` (`Show Evidence Inspector (Judges)`), run any scenario or message, and click the `details.inspector > summary` disclosure header on an assistant card.

## Driving it with the browser subagent

Preconditions:

- BetaG is healthy at `http://127.0.0.1:18080` (`mode: "mock"`).
- Fresh page load so default hidden state of `#inspector-toggle` can also be confirmed.

- **Confirm Default Hidden State.** On initial load, open `#menu-btn` and verify `#inspector-toggle` is unchecked and `#mode-status-text` displays `Mock Mode · Browser voice fallback`.
- **Enable Judge Mode.** Check `#inspector-toggle` (label `#lbl-inspector-toggle`: `Show Evidence Inspector (Judges)`).
- **Generate Multi-Turn Reconciled Card.** Run `A1` (`.demo-chip[data-text^="08 Nov 2026"]`), then re-open `#menu-btn` and run `A2` (`.demo-chip[data-text^="12 Nov 2025"]`).
- **Verify Trust Pill.** On the Turn 2 `.msg-assistant` card, confirm `.judge-trust-pill` is visible (does not have `.hidden`) and shows `Deterministic · Mock`, `HMAC · Zero-PII`, and `2 reconciled`.
- **Expand Evidence Inspector.** Click `details.inspector > summary` (`Evidence Inspector · 2-Agent + Deterministic Trace`) on the Turn 2 card so `details.inspector[open]` is true.
- **Verify 3-Stage Pipeline Trace & HMAC Badge.** Inside `.pipeline-trace`, verify:
  - `.pipeline-header` shows `Neuro-Symbolic Verification Pipeline` and `MOCK MODE`.
  - Exactly 3 `.pipe-step` elements render (`Stage 1 · Conservative Parser`, `Agent 2 · VerifierAgent (Critic)` with `DETERMINISTIC` pill, and `Stage 3 · Deterministic Engine` with `RULE-LOCKED` pill and `Verdict: NOT_YET_CONFIRMED · Linkage: DIFFERENT_SUBMISSIONS · Ledger: 2`).
  - `.pipe-hmac-bar` renders `HMAC-Signed Zero-PII Ledger` alongside `.pipe-hmac-sig` matching `^sig:.{10}$`.
- **Verify Toggle-Off Cleanup.** Open `#menu-btn` and uncheck `#inspector-toggle`. Confirm `.judge-trust-pill` and `details.inspector` regain the `.hidden` class immediately without reloading.
- **Proof.** Capture a screenshot with `details.inspector` expanded showing `.judge-trust-pill`, all 3 `.pipe-step` stages, and `.pipe-hmac-bar` (`sig:...`), and confirm `0` console/page errors.

## Gotchas

- In `BETAG_MODE=mock`, Stage 1 displays `Stage 1 · Conservative Parser` and Stage 2 displays `DETERMINISTIC` (because no live Gemini LLM call is made). `Agent 1 · ExtractorAgent`, `PASSED` / `CORRECTED`, and `.pipe-issues-box` only appear when running live `GEMINI_API_KEY` mode (`mode: "gemini"`).
- Toggling `#inspector-toggle` mid-conversation toggles `.hidden` on all existing `.inspector` and `.judge-trust-pill` elements in the DOM — you do not need to re-send a turn to inspect an earlier card.
- Ensure none of the `<pre>` JSON blocks inside `details.inspector` ever expose raw 12-digit Aadhaar numbers, raw OTP digits, or unmasked full Pramaan IDs (only masked `XXXX4491` / `XXXX8812`).
