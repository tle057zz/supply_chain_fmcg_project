# Day 5.4 — Schedule proof run

**Status:** PASS  
**Built at:** 2026-12-19T12:38:25Z

## Part A — two unattended ticks

- Scheduler advanced release_seq 1 → 2 without manual intervention.
- Gold `current_snapshot` showed 1 order and 1 late outcome.
- `run_history.jsonl` recorded two `ok` ticks.

## Part B — fail after release, recover next tick

- Forced Silver INSERT failure on `synthetic_order_b` after Bronze load.
- Pending marker retained; Gold snapshot unchanged; Bronze row count = 1.
- Next schedule tick auto-recovered (`recovered=true`, release skipped).
- No duplicate Bronze rows; orders became 2; `snapshot_at` advanced.

## Artifacts

- Run log: `reports/day5/runs/day5_proof_run.txt`
- Summary: `reports/day5/runs/day5_proof_summary.json`
