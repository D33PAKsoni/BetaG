# Multi-turn reconciliation & timeline

Multi-turn reconciliation lets an elder share a 2026 Jeevan Pramaan ID first and an older 2025 bank acceptance SMS second (or attach a mixed-year screenshot) without BetaG falsely claiming the new year's certificate is accepted. BetaG reconciles both turns inside a tamper-evident HMAC session token and renders a sorted year-by-year timeline comparison strip (`2025 vs 2026`).

## Sub-features

- `reconcile-a1-id-only` evaluates a 2026 Pramaan ID generation SMS as `NOT_YET_CONFIRMED` with masked ID `XXXX4491`.
- `reconcile-a2-cross-turn` merges a second-turn 2025 SBI acceptance SMS with Turn 1 and keeps the verdict `NOT_YET_CONFIRMED` with linkage `DIFFERENT_SUBMISSIONS`.
- `reconcile-timeline-strip` renders `.tl-compare-strip` with color-coded `.tl-year-chip` pills (`2025` vs `2026`) and the `.tl-linkage-pill` (`2 alag submissions` / `Different submissions`).
- `reconcile-meera-mixed` separates 2024 Central Bank CPPC acceptance from 2025 Pramaan ID generation in a single mixed SMS screenshot (`meera_mixed_history`).
- `reconcile-sparsh-rejection` classifies a SPARSH agency mismatch rejection (`sparsh_rejection`) as `ACTION_NEEDED` with zero false scam alarm.

## How to get to it (user POV)

- Open the top-right **Menu** (`#menu-btn`) or click the Welcome Hero **Demo** tile (`.hero-tile-demo`), then click demo chips `A1` and `A2` sequentially.
- Click the `Meera's mixed SMS screenshot (2024 vs 2025)` or `SPARSH agency mismatch rejection` demo chips in `#options-drawer`.
- Paste two SMS messages turn-by-turn into `#message-input` and submit with `#send-btn` (or press `Enter`).
- Attach a local PNG/JPEG/WebP screenshot via `#photo-btn-lbl` (`#image-input`) or `.hero-tile-photo`.

## Driving it with the browser subagent

Preconditions:

- BetaG is healthy at `http://127.0.0.1:18080` (`mode: "mock"`).
- Chat stream is reset to a fresh Welcome Hero (no prior `.msg-user` bubbles).

- **Open Demo Drawer.** Click `#menu-btn` (accessible name `Menu`, `aria-expanded` transitions from `"false"` to `"true"`) or click `.hero-tile-demo`. `#options-drawer` loses the `hidden` class and reveals all 5 `.demo-chip` buttons.
- **Send Turn 1 (A1: 2026 Pramaan ID).** Click `.demo-chip[data-text^="08 Nov 2026"]`. The drawer closes, a `.msg-user` bubble appears with redacted ID `[ID-REDACTED]` (because `sanitizeShareText` masks Pramaan IDs in user echoes), and an `.msg-assistant.msg-assistant-unconfirmed` card renders with `.status-badge.badge-NOT_YET_CONFIRMED` (`Abhi pakka nahi hua` in Hinglish).
- **Send Turn 2 (A2: 2025 Accepted SMS).** Click `#menu-btn`, then click `.demo-chip[data-text^="12 Nov 2025"]`. A second `.msg-assistant.msg-assistant-unconfirmed` card renders.
- **Verify Year-by-Year Timeline Strip.** Inspect `.evidence-timeline` inside the Turn 2 assistant card. Confirm `.tl-compare-strip` displays two `.tl-year-chip` pills (2025 accepted vs 2026 ID generated), a `.tl-vs-sep` separator, and `.tl-linkage-pill` indicating two separate submissions (`2 alag submissions` / `Different submissions`), followed by two `.tl-item` entries ordered chronologically (2025 first, 2026 second).
- **Verify Mixed Screenshot & Rejection (optional full sweep).** Reset via `#menu-btn` -> `#new-chat-btn`. Run `.demo-chip[data-sample="meera_mixed_history"]` and verify `.badge-NOT_YET_CONFIRMED` plus a 2-item `.evidence-timeline` (2024 vs 2025). Reset again, run `.demo-chip[data-sample="sparsh_rejection"]`, and verify `.msg-assistant-action` with `.badge-ACTION_NEEDED` and no `.scam-alarm-strip` or `.warning-banner`.
- **Proof.** Capture a screenshot of the Turn 2 reconciled card showing `.badge-NOT_YET_CONFIRMED`, `.tl-compare-strip` (2025 vs 2026), and `.tl-item` timeline entries, and verify `0` browser console/page errors.

## Gotchas

- Clicking any `.demo-chip` automatically closes `#options-drawer` — you must click `#menu-btn` again before clicking `A2`.
- Do not click `#new-chat-btn` between `A1` and `A2`, or `sessionState` will reset and Turn 2 will evaluate 2025 in isolation instead of reconciling across turns.
- In Mock Mode, uploading a brand-new custom image (without `sample_id`) does not run OCR; use the built-in `data-sample` chips (`meera_mixed_history`, `sparsh_rejection`, `pension_scam_warning`) or pasted SMS text for deterministic offline tests.
- `.evidence-timeline` only renders when `data.timeline.length >= 2` (so Turn 1 `A1` alone has no timeline strip; it appears on Turn 2 `A2` or on `meera_mixed_history`).
