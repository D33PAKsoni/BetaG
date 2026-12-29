---
name: verify-betag-safety
description: "Run BetaG's exhaustive bounded state-space formal safety verifier against app.ledger and app.decision_engine (depth 4, 5 invariants, plus 5-fault mutation proof). Use whenever editing app/ledger.py, app/decision_engine.py, app/schemas.py, or multi-turn session reconciliation in app/main.py."
---

# Verify BetaG Safety Kernel

This skill checks BetaG's five non-negotiable multi-turn safety invariants directly against the real Python implementation in `app/ledger.py` and `app/decision_engine.py`, across every reachable turn sequence up to depth 4 (1,056 distinct states, 3,652 transitions, 16,104 concrete paths, 60 commutativity checks).

## When to Run This Check

Run this verifier before completing any edit that touches:

- `e:\BetaG\app\ledger.py`: `merge_evidence_into_ledger`, `ledger_to_evidence_items`, `_dedup_key`, `MAX_LEDGER_RECORDS`
- `e:\BetaG\app\decision_engine.py`: `evaluate_evidence`, `is_high_warning_item`, `evaluate_warning_signs`, `_carry_forward_warning`, `_date_info`, `_compare_item_order`, `_compute_display_status`
- `e:\BetaG\app\schemas.py`: `EvidenceItem`, `ExtractionResult`, `LedgerRecord`, `SessionState`, `DecisionResult`, `DisplayStatusType`
- `e:\BetaG\app\main.py`: multi-turn `updated_ledger` / `reconciled_pool` / `updated_state` wiring in `chat`

## Coverage Record & Sync Anchor

Workspace `e:\BetaG` is not currently a git repository (`git rev-parse HEAD` is unavailable). Sync is tracked by SHA-256 hashes of the covered files at `APP_VERSION = "0.4.0"` (if git is initialized later, record the sync commit SHA here as well).

| Covered File | Covered Functions / Symbols | Last Verified SHA-256 |
| --- | --- | --- |
| `e:\BetaG\app\ledger.py` | `merge_evidence_into_ledger`, `ledger_to_evidence_items`, `_dedup_key` | `496D02A02E917FADA0D5CE278F5E705E0F2C2BD453860892AC2FC13C3656C967` |
| `e:\BetaG\app\decision_engine.py` | `evaluate_evidence`, `is_high_warning_item`, `evaluate_warning_signs`, `_carry_forward_warning`, `_date_info`, `_compare_item_order`, `_compute_display_status` | `AF05D7B7E4558E873B9A7E74879256C7A73C574ECD45ABDA5ED5F699D65617CB` |
| `e:\BetaG\app\schemas.py` | `EvidenceItem`, `ExtractionResult`, `LedgerRecord`, `SessionState`, `DecisionResult` | `C82A0E119654D0DC9B058A6904FDBDCDC7108E2BEF552C92FCB34A5AB6B7FD77` |
| `e:\BetaG\app\main.py` | `chat` session-token & ledger-to-engine wiring | `9D734B93B5CC1ED766D7700886E427CA777DF926C851853A5E8375BB6CF52B85` |

Check whether any covered file changed since last sync:

```powershell
Get-FileHash e:\BetaG\app\ledger.py, e:\BetaG\app\decision_engine.py, e:\BetaG\app\schemas.py, e:\BetaG\app\main.py -Algorithm SHA256 | Format-Table -AutoSize
```

Only update the hashes above (or a git sync commit) **after** confirming that `e:\BetaG\formal\betag_safety_verify.py` still matches the real step transition in `app/main.py` and passes both commands below.

## Exact Rerun Commands

Run from `e:\BetaG` in Windows PowerShell 5.1:

```powershell
# 1. Exhaustive depth-4 safety verification against real code (must exit 0, 5/5 PASS)
e:\BetaG\.venv\Scripts\python.exe e:\BetaG\formal\betag_safety_verify.py

# 2. Mutation-catch proof (must exit 0, 5/5 CAUGHT, zero files modified on disk)
e:\BetaG\.venv\Scripts\python.exe e:\BetaG\formal\betag_safety_verify.py --check-mutations
```

Optional flags:
- `--depth N`: change turn depth bound (default `4`).
- `--dump-edges`: print all observed coarse operator state transitions.

## The Five Invariants Checked

1. **INV-1:** Never emit `display_status == "EVIDENCE_SHOWS_ACCEPTED"` when the ledger holds a newer-year `PRAMAAN_ID_GENERATED` or `REJECTED` record, a same-ID `ACCEPTED`/`REJECTED` conflict, or an unresolved `DIFFERENT_SUBMISSIONS` conflict.
2. **INV-2:** Always emit `display_status == "SUSPICIOUS_UNVERIFIED"` and `safety_priority == "WARNING_FIRST"` when the current turn has a `HIGH_WARNING` item or immediately follows a `HIGH_WARNING` turn via follow-up without new clean official evidence.
3. **INV-3:** Never allow a `HIGH_WARNING` item (OTP, APK, payment, `.apk` URL, or urgent threat + shortener/unfamiliar URL) to enter `updated_ledger`.
4. **INV-4:** Clean official turn pairs `(A, B)` must be commutative (`A -> B` and `B -> A` yield identical `verdict`, `display_status`, and `linkage_status`).
5. **INV-5:** A stale `2021` acceptance, blurry photo, or user recollection/negation must never yield `display_status == "EVIDENCE_SHOWS_ACCEPTED"`.

## Real Bug vs. Model Drift

When `betag_safety_verify.py` fails, read the printed shortest counterexample trace (for example `ACCEPTED_2025 -> GENERATED_2026`) and replay those exact turns mentally or in a unit test against `app/main.py`:

- **Real safety bug (fix `app/` code, never weaken the invariant):**
  - The counterexample is a valid user journey in `app/main.py` and violates one of INV-1 through INV-5.
  - Fix the bug in `app/ledger.py` or `app/decision_engine.py`, rerun both verification commands, and add a regression test in `tests/`.
- **Model drift (update `formal/betag_safety_verify.py` only when the change is intentional):**
  - `app/main.py` changed how `SessionState` is updated between turns and `step_real_system()` in `formal/betag_safety_verify.py` no longer mirrors `app/main.py`.
  - Schema fields or enum values in `app/schemas.py` changed (causing `ValidationError` or `AttributeError`).
  - `MUT-4` raises `RuntimeError("Could not locate deterministic sort line...")` because the sort line in `app/decision_engine.py` was refactored; update `target_line` in `_mut4_skip_year_first_sort` to match the new sort line and confirm `--check-mutations` catches 5/5 again.
  - A new safety-relevant evidence type or follow-up path was added; add a corresponding concrete action to `build_action_catalog()` and verify `--check-mutations` still catches 5/5.

## Artifacts & Scope Reminder

- Verifier: `e:\BetaG\formal\betag_safety_verify.py`
- Operator statechart: `e:\BetaG\formal\betag_statechart.mmd`
- Proof report & explicit exclusions: `e:\BetaG\formal\SAFETY_PROOF.md`

This check covers the deterministic ledger and decision kernel up to depth 4 over 11 actions. It does not verify Gemini extraction accuracy, `app/response_builder.py` phrasing, ledger eviction past 12 items, or multi-stale-year uploads (two distinct stale acceptances in one ledger).
