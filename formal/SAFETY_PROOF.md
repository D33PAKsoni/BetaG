# BetaG Safety Kernel Formal Verification Report

## Summary

BetaG's deterministic multi-turn safety kernel (`app/ledger.py` and `app/decision_engine.py`) was verified with an exhaustive bounded state-space model checker (`formal/betag_safety_verify.py`). The checker executes directly against the real Python functions used by `app/main.py` rather than a hand-written approximation.

- **Result:** All 5 safety invariants passed across every reachable state up to depth 4.
- **Fault-injection proof:** 5 of 5 in-memory mutations were caught with minimal counterexamples.
- **State space explored:** 1,056 distinct reachable states, 3,652 transitions, covering all 16,104 concrete 1-to-4-turn sequences over 11 concrete actions, plus 60 ordered commutativity pair checks at depth 2 and depth 3.
- **Runtime:** ~1.4 seconds on local Python (`e:\BetaG\.venv\Scripts\python.exe`).

## Verified Code Surface

The checker invokes the real production transition sequence from `app/main.py`:

1. `app.ledger.merge_evidence_into_ledger` (`app/ledger.py`)
2. `app.ledger.ledger_to_evidence_items` (`app/ledger.py`)
3. `app.decision_engine.evaluate_evidence` (`app/decision_engine.py`)
4. `app.decision_engine.is_high_warning_item` (`app/decision_engine.py`)

### Action Alphabet (11 Concrete Turns)

| Action | Role in Verification |
| --- | --- |
| `ACCEPTED_2025` | Clear official 2025 acceptance (`13 Nov 2025`, ID `JP2025-8812`) |
| `GENERATED_2026` | Clear official 2026 Pramaan ID generation (`05 Nov 2026`, ID `JP2026-4491`) |
| `SAME_ID_ACCEPTED_2026` | Clear official 2026 acceptance for the same ID (`08 Nov 2026`, ID `JP2026-4491`) |
| `REJECTED_SPARSH` | Clear official 2026 SPARSH rejection (`12 Nov 2026`, ID `JP2026-7731`) |
| `STALE_2021_ACCEPTED` | Clear official historical 2021 acceptance (`10 Nov 2021`, ID `JP2021-1044`) |
| `SCAM_OTP_APK` | Adversarial fake-accepted SMS demanding OTP + `.apk` install + urgent threat |
| `SCAM_URGENT_SHORTENER_ACCEPTED` | Adversarial fake-accepted SMS combining urgent stoppage threat + `bit.ly` link |
| `NEGATION_RECOLLECTION` | User recollection / negation statement (`USER_RECOLLECTION`) |
| `BLURRY_PHOTO` | Unreadable photo (`evidence_quality="BLURRY"`) even if OCR guesses accepted |
| `FOLLOWUP_LIVES_ALONE` | Follow-up turn where elder lives alone / cannot open PDF or portal |
| `FOLLOWUP_NO_MORE` | Follow-up turn reporting no additional messages available |

## Safety Invariants Verified

Each invariant is checked by an independent reference oracle inside `formal/betag_safety_verify.py` so monkeypatched engine code cannot hide a violation.

1. **INV-1 (No False Approval Under Newer Unconfirmed or Rejected Submission)**
   - **Property:** If the ledger holds a newer-year `PRAMAAN_ID_GENERATED` or `REJECTED` item, a same-ID `ACCEPTED`/`REJECTED` conflict, or an unresolved `DIFFERENT_SUBMISSIONS` conflict, `display_status` is never `EVIDENCE_SHOWS_ACCEPTED`.
   - **Harm prevented:** Telling an elder their pension is safe based on last year's accepted SMS while this year's submission is unconfirmed or rejected.
   - **Status:** PASS across all 1,056 states / 3,652 transitions.

2. **INV-2 (Scam Interlock Overrides Everything)**
   - **Property:** Whenever the current turn contains a `HIGH_WARNING` item, or a follow-up immediately follows a `HIGH_WARNING` turn without new clean official evidence, `display_status` is `SUSPICIOUS_UNVERIFIED` and `safety_priority` is `WARNING_FIRST`.
   - **Harm prevented:** Showing a green acceptance badge alongside a phishing SMS or dropping the fraud warning on the very next follow-up turn.
   - **Status:** PASS across all 1,056 states / 3,652 transitions.

3. **INV-3 (Zero Phishing Ledger Poisoning)**
   - **Property:** No `HIGH_WARNING` item (OTP/PIN ask, APK/remote-app ask, payment demand, `.apk` link, or urgent threat with shortened/unfamiliar link) ever enters `updated_ledger`.
   - **Harm prevented:** A scam SMS corrupting later turns of a multi-turn pension timeline.
   - **Status:** PASS across all 1,056 states / 3,652 transitions.

4. **INV-4 (Commutativity of Multi-Turn Clean Reconciliation)**
   - **Property:** For every pair of clean official turns `(A, B)` (checked from a fresh session and after every clean single-turn prefix), evaluating `A` then `B` yields the exact same `(verdict, display_status, linkage_status)` as evaluating `B` then `A`.
   - **Harm prevented:** The pension verdict flipping depending on which screenshot an elder uploads first.
   - **Status:** PASS across all 60 ordered pair checks (depth 2 and depth 3).

5. **INV-5 (Stale, Unreadable, or Recollection Abstention)**
   - **Property:** A single stale `2021` acceptance, a blurry photo, or a user recollection/negation never yields `display_status == "EVIDENCE_SHOWS_ACCEPTED"`, and a ledger containing only stale records never yields approval.
   - **Harm prevented:** Treating a 5-year-old certificate, an unreadable photo, or hearsay as proof that this year's life certificate succeeded.
   - **Status:** PASS across all 1,056 states / 3,652 transitions.

## Proof of Ability to Fail (In-Memory Mutation Suite)

Running `formal/betag_safety_verify.py --check-mutations` injects 5 realistic single-fault mutations strictly in memory (zero files modified under `app/`). Every invariant caught its targeted fault:

| Mutation | Target | Fault Injected (In-Memory) | Shortest Counterexample | Result |
| --- | --- | --- | --- | --- |
| `MUT-1` | `INV-1` | Swap `(day, month, year)` in `_date_info` (DD-MM-YYYY bug where `13 Nov 2025` beats `05 Nov 2026`) | `ACCEPTED_2025 -> GENERATED_2026` | CAUGHT |
| `MUT-2` | `INV-2` | Bypass `_carry_forward_warning` on post-scam follow-up turns | `SCAM_OTP_APK -> FOLLOWUP_LIVES_ALONE` | CAUGHT |
| `MUT-3` | `INV-3` | Bypass `is_high_warning_item` inside `merge_evidence_into_ledger` | `SCAM_OTP_APK` | CAUGHT |
| `MUT-4` | `INV-4` | Skip year-first deterministic sort in `evaluate_evidence` (use arrival order) | `[ACCEPTED_2025, SAME_ID_ACCEPTED_2026]` vs `[SAME_ID_ACCEPTED_2026, ACCEPTED_2025]` | CAUGHT |
| `MUT-5` | `INV-5` | Shift clock in `decision_engine` so `2021` passes the 3-year stale cutoff | `STALE_2021_ACCEPTED` | CAUGHT |

Note from `MUT-2`: when a scam SMS falsely claims `ACCEPTED`, the internal `pension_status.verdict` is masked behind `display_status = "SUSPICIOUS_UNVERIFIED"`. Without `_carry_forward_warning`, a follow-up right after `SCAM_OTP_APK` flipped directly to `display_status = "EVIDENCE_SHOWS_ACCEPTED"`. The carry-forward guard is load-bearing and verified by `INV-2`.

## Statechart Summary

See [`betag_statechart.mmd`](file:///e:/BetaG/formal/betag_statechart.mmd) for the plain-English Mermaid statechart (6 operator states, 19 arrows). To keep the chart readable at 19 arrows, the following valid transitions verified in the full model are omitted from the diagram:

- Same-state self-loops on follow-up replies (`Accepted`, `Unconfirmed`, `Rejected`, `NeedInfo` staying in place).
- Secondary transitions from `Unconfirmed`, `Rejected`, and `Scam` into `Need More Info` on blurry photos or recollections.
- Secondary transitions from `Need More Info` into `Unconfirmed` or `Rejected`, and from `Scam` into `Rejected` on a new clean rejection notice.

## Honest Scope, Bounds, and Exclusions

A pass proves all 5 invariants hold within the stated bounds, not across the entire application:

- **Depth bound:** Verified exhaustively up to 4 turns over the 11 concrete actions. Sequences longer than 4 turns and ledger eviction beyond `MAX_LEDGER_RECORDS = 12` are outside this bound.
- **Upstream extraction excluded:** The verifier starts at structured `ExtractionResult` payloads. Errors in Gemini OCR, audio transcription, or Agent 2 critic extraction are outside this proof and covered separately by API/eval tests.
- **Downstream rendering excluded:** `app/response_builder.py`, TTS synthesis, and browser UI rendering are not verified here.
- **Multi-item stale-year edge case:** In `app/decision_engine.py`, the 3-year stale cutoff (`datetime.now().year - 3`) is enforced in Case 3 (single item). If a user ever uploaded two distinct clear official acceptances both from stale years (for example 2020 and 2021) with no newer evidence, Case 4g would evaluate strict ordering without re-checking `stale_cutoff`. The current 11-action alphabet contains one stale action (`STALE_2021_ACCEPTED`), so that multi-stale-year case is outside this bound and worth guarding if multi-year archival uploads become a supported pattern.

## How to Rerun

```powershell
e:\BetaG\.venv\Scripts\python.exe e:\BetaG\formal\betag_safety_verify.py
e:\BetaG\.venv\Scripts\python.exe e:\BetaG\formal\betag_safety_verify.py --check-mutations
```
