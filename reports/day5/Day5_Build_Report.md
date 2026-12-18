# Day 5 — Orchestration schedule (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 5 tab).

**Status:** Complete (5.1–5.4)  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 5  
**Done when:** Timer alone advances watermark and refreshes KPIs.

---

## 1. Goal

Wire the Day 2–4 stages into one job the demo can run on a timer: release (or recover) one batch, publish through Gold, reconcile, and leave an auditable history.

```text
schedule tick
  → run_once (lock)
      → release next batch  OR  recover pending
      → Bronze → Silver → Gold → reconcile (pipeline + freshness)
      → append run_history.jsonl
  → gold.current_snapshot advances when Silver fingerprint changes
```

### Orchestration diagram

[![Schedule ticks call run-once, which releases or recovers a batch through Bronze, Silver, and Gold reconcile, then updates current_snapshot and run_history.](../assets/orchestration-layer.svg)](../assets/orchestration-layer.svg)

| Piece | Role |
|---|---|
| `run_once.py` | One locked end-to-end pass; pending marker before release |
| `schedule.py` | Interval loop calling the same `execute_run` path |
| `run_history.jsonl` | Durable tick log (status, stages, snapshot_at, errors) |
| `prove_day5.py` | Disposable-Postgres proof for two ticks + fail/recover |

Setup: [`docs/Day5_Run_Once.md`](../../docs/Day5_Run_Once.md).

---

## 2. Task status overview

| Task | Title | Status | Primary artifacts |
|---|---|---|---|
| 5.1 | Manual run-once | Done | `orchestration/run_once.py` |
| 5.2 | Auto-recover pending | Done | same path; no `--resume` required |
| 5.3 | Schedule + run history | Done | `schedule.py`, `run_schedule.sh`, `run_history.jsonl` |
| 5.4 | Unattended proof | Done | `prove_day5.py`, `reports/day5/runs/day5_proof_*` |

Related Gold fix during Day 5 live run: market×mode KPI join uses `LEFT JOIN` so released outcomes without an order yet count under **UNKNOWN** market (see `docs/Day1_KPI_Catalog_v0.md`).

---

## 3. Day 5.1 — Manual run-once

### What we did

- Single entry: `python3 -m orchestration.run_once`
- Stages: release → Bronze (`--batch-id`) → Silver (`--batch-id`) → Gold → reconcile `pipeline` + `freshness`
- Schedule lock: `run_once.lock` (non-blocking flock)
- Pending marker written **before** release can advance the watermark

### Live warehouse smoke (Render demo checkpoint)

Processed batch **6**: `transactions_shipping_outcome_2015-01-16_0003` (1,000 outcomes).

| Metric | Before | After |
|---|---|---|
| Watermark | `2015-01-18T14:51:00` (seq 5) | **`2015-01-22T05:45:00` (seq 6)** |
| Orders / units / revenue / profit | 1,019 / 6,668 / 532,993.52 / 63,179.56 | unchanged |
| Outcomes / late / late rate | 2,000 / 993 / 49.65% | **3,000 / 1,546 / 51.53%** |
| Market×mode slices | 4 | **8** (4 LATAM + 4 UNKNOWN) |

First reconcile failed on slice outcome sums (117 outcomes had no order yet). After the UNKNOWN-market Gold fix + rebuild, pipeline and freshness gates **PASS**.

### Commands

```bash
./pipelines/replay/run_replay_checkpoint.sh status
python3 -m orchestration.run_once
```

---

## 4. Day 5.2 — Auto-recover

### What we did

- If `run_once_pending.json` exists, the **next** invocation finishes that batch first (prints `[recover]…`).
- Does **not** release the next schedule step while pending.
- `--resume` remains optional; errors only when nothing is pending.
- Wrong `--incoming-dir` / `--env-file` vs pending record → hard fail (safe).

### Verify

```bash
# After a mid-pipeline failure, same options:
python3 -m orchestration.run_once
```

Unit coverage: `tests/test_run_once.py` (auto-recover + lock + real Postgres opt-in).

---

## 5. Day 5.3 — Schedule + run history

### What we did

- Timer: `./orchestration/run_schedule.sh --interval-seconds 300` (or `--ticks N` for demos)
- Same `execute_run` as manual run-once
- Each tick appends one JSON line to `<events-dir>/run_history.jsonl`:

| Field | Meaning |
|---|---|
| `status` | `ok` / `failed` / `idle` |
| `batch_id`, `release_seq`, `recovered` | What ran |
| `stages[]` | Per-stage `ok` / `failed` / `skipped` |
| `accepted_count`, `quarantined_count` | Silver ledger (best-effort) |
| `snapshot_at`, `watermark` | Freshness + demo clock |
| `error` | Failure message when status=`failed` |

### Commands

```bash
./orchestration/run_schedule.sh --ticks 2 --interval-seconds 5
./orchestration/run_schedule.sh --interval-seconds 300
```

Unit coverage: `tests/test_schedule.py` (history fail/recover + two ticks).

---

## 6. Day 5.4 — Unattended proof

Disposable local Postgres + synthetic batches only — **does not** touch Render credentials or the demo checkpoint.

```bash
./orchestration/run_prove_day5.sh
```

### Part A — two unattended ticks

| Check | Result |
|---|---|
| release_seq | 1 → **2** |
| watermark | `2024-01-04T10:00:00` |
| Gold orders / outcomes / late | **1 / 1 / 1** |
| history | 2 × `ok` |

### Part B — fail after release, recover next tick

| Check | Result |
|---|---|
| Forced Silver failure on `synthetic_order_b` | pending kept; Gold unchanged |
| Bronze rows for that batch | **1** before and after recover |
| Next tick | `recovered=true`, release skipped |
| Final | orders **2**, watermark `2024-01-07T10:00:00`, `snapshot_at` advanced |

### Run capture

- `reports/day5/runs/day5_proof_run.txt`
- `reports/day5/runs/day5_proof_summary.json`
- `reports/day5/runs/day5_proof_report.md`

---

## 7. Acceptance vs plan

| Plan item | Met? |
|---|---|
| Wire release → ingest → validate → gold | Yes (5.1) |
| Auto-recover / safe retry | Yes (5.2) |
| Schedule every N minutes | Yes (5.3) |
| Run history + failure visibility | Yes (5.3) |
| Timer alone advances watermark + KPIs | Yes (5.4 proof) |

---

## 8. Day 5 complete — next

- FastAPI: health, KPIs, orders, pipeline runs, quality → **Day 6** (complete — see `reports/day6/Day6_Build_Report.md`)
