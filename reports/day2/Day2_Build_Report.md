# Day 2 — Batch replay design (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 2 sections as short pages).

**Status:** Complete (2.1–2.4)  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 2  
**Done when:** You can release batch N, then N+1, without future leakage at order time.

---

## 1. Goal and why Day 2 exists

Day 1 loaded **all history** into Bronze once. The product demo is not “query a full warehouse”; it is:

```text
Release next batch → validate → refresh KPIs → detect anomaly → show in UI
```

Day 2 designs the **simulated source feed**:

1. Slice history into ~1k-row chronological batches.
2. Split **order** events from **shipping outcomes** (no future labels at order time).
3. Persist a **checkpoint / watermark** so release is restartable.
4. Provide **clean** and **anomaly** profiles (delay spike) for later detection demos.

**Why not only use Render Bronze?**  
Bronze answers “is the data complete?” Batches answer “what arrives next on the schedule?” Generating batches **from** Bronze (not re-reading private CSVs) keeps Render as source of truth while still producing checksummed release payloads.

---

## 2. Task status overview

| Task | Title | Status | Primary artifacts |
|---|---|---|---|
| 2.1 | Chronological ~1k batches | Done | `data/batches/clean/` |
| 2.2 | Order vs shipping-outcome split | Done | `data/batches/events/clean/` + reports |
| 2.3 | Checkpoint / watermark | Done | `checkpoint.json` + reports |
| 2.4 | Clean + anomaly profiles | Done | `anomaly_delay_spike/` + reports |

---

## 3. Day 2.1 — Chronological batches

### What we did

- Script: `pipelines/replay/split_chronological_batches.py`
- Runner: `./pipelines/replay/run_split_batches.sh`
- Read `bronze.order_items` on Render (via `.db_env`), ordered by `order_date`, `order_item_id`.
- Wrote ~1,000-row CSV batches + sidecars + `manifest.json` under `data/batches/clean/`.
- Interim `event_type=transaction` (full row still included outcomes; split deferred to 2.2).

### Results

| Metric | Value |
|---|---|
| Source | `bronze.order_items` @ Render |
| Bronze / batched rows | 180,519 |
| Batch size target | 1,000 |
| Batch count | **181** (last batch 519 rows) |
| First batch | `transactions_transaction_2015-01-01_0001` |
| Last batch | `transactions_transaction_2018-01-24_0181` |
| Event time range | 2015-01-01 → 2018-01-31 |

### Reasoning

- ~1k rows ≈ manageable demo “daily-ish” chunks (plan baseline: ~181 batches).
- Sort by order date makes replay chronological instead of arbitrary CSV file order.
- Pulling from Bronze avoids treating local CSV as a second source of truth after Day 1.
- Output is gitignored (`data/batches/`) because payloads inherit PII from source.

### Commands

```bash
./pipelines/replay/run_split_batches.sh
./pipelines/replay/run_split_batches.sh --limit 2500   # smoke
./pipelines/replay/run_split_batches.sh --force        # rebuild
```

---

## 4. Day 2.2 — Order vs shipping-outcome split

### What we did

- Script: `pipelines/replay/split_order_outcome_events.py`
- Runner: `./pipelines/replay/run_split_order_outcome.sh`
- Default input: Day 2.1 batches (`data/batches/clean/`); optional `--from-render`.
- Each transaction row becomes:
  - **order** event at `order_date` (49 columns)
  - **shipping_outcome** event at `shipping_date` (9 columns)
- Built interleaved `release_schedule.json` (orders before outcomes on time ties).
- Verified order CSVs contain **no** outcome-only fields.

### Results

| Metric | Value |
|---|---|
| Source transaction rows | 180,519 |
| Order events / batches | 180,519 / **181** |
| Outcome events / batches | 180,519 / **181** |
| Release steps | **362** |
| Total event rows | 361,038 |
| Order time range | 2015-01-01 → 2018-01-31 |
| Outcome time range | 2015-01-03 → 2018-02-06 |
| Leakage check | **PASS** |

**Excluded from order payloads (future / observed outcomes):**

- `shipping_date`
- `days_for_shipping_real`
- `delivery_status`
- `late_delivery_risk`

**Kept on orders:** identity, product, commercial fields, `days_for_shipment_scheduled`, `shipping_mode`, `order_date` (available at creation per project plan §6.1).

### Reasoning

- Real operations learn “was it late?” only after shipping/delivery — not at checkout.
- Risk models and open-order UI must not see `Late_delivery_risk` early (leakage).
- Separate timelines: orders start 2015-01-01; first outcomes 2015-01-03 — schedule interleaving mirrors that lag.
- Schema versions: `bronze_order_event_v0` / `bronze_shipping_outcome_event_v0`.

### Commands

```bash
./pipelines/replay/run_split_order_outcome.sh
./pipelines/replay/run_split_order_outcome.sh --force
```

### Run capture

- `reports/day2/runs/day2_order_outcome_split_run.txt`
- `reports/day2/runs/day2_order_outcome_split_summary.json`
- `reports/day2/runs/day2_order_outcome_split_report.md`

---

## 5. Day 2.3 — Checkpoint / watermark (restartable releaser)

### What “restartable releaser” means

Release the **next** scheduled batch, **remember** progress, and if you stop or fail, **continue from there** — do not restart from batch 1.

### What we did

- Script: `pipelines/replay/replay_checkpoint.py`
- Runner: `./pipelines/replay/run_replay_checkpoint.sh`
- Commands: `status` | `next` | `reset`
- On accept: verify sidecar checksum → copy payload to `data/batches/incoming/...` → advance checkpoint.
- On failure: checkpoint **unchanged** (safe retry).
- Persist: `last_release_seq`, `last_batch_id`, `watermark`, `release_history.jsonl`.

**Watermark note:** Order and outcome windows overlap in event time, so gating uses contiguous `release_seq` (not `event_time_start ≥ watermark`). Watermark is the demo **as-of** clock after each accepted step.

### Results (captured restartability demo)

Sequence: reset → dry-run → release 3 → stop → resume 2 more.

| After demo | Value |
|---|---|
| last_release_seq | **5 / 362** |
| last_batch_id | `transactions_order_2015-01-12_0003` |
| watermark | `2015-01-18T14:51:00` |
| incoming CSV payloads | 5 |

Evidence: after three releases, checkpoint sat at seq 3; resume released seq 4–5 only.

### Reasoning

- Scheduled demos and failed runs need resume semantics (project plan §5.2).
- Checksum gate starts enforcing the Day 1 contract before Day 3 full ingest.
- Incoming folder simulates “files that just arrived” for later pipeline stages.

### Commands

```bash
./pipelines/replay/run_replay_checkpoint.sh status
./pipelines/replay/run_replay_checkpoint.sh next
./pipelines/replay/run_replay_checkpoint.sh next --count 3
./pipelines/replay/run_replay_checkpoint.sh next --dry-run
./pipelines/replay/run_replay_checkpoint.sh reset --to-seq 0 --clear-incoming
```

### Run capture

- `reports/day2/runs/day2_checkpoint_watermark_run.txt`
- `reports/day2/runs/day2_checkpoint_watermark_summary.json`
- `reports/day2/runs/day2_checkpoint_watermark_report.md`

---

## 6. Day 2.4 — Clean + anomaly profiles (delay spike)

### What we did

- Script: `pipelines/replay/build_anomaly_profiles.py`
- Runner: `./pipelines/replay/run_build_anomaly_profiles.sh`
- Left **clean** profile as-is at `data/batches/events/clean/`.
- Built **anomaly_delay_spike** by copying clean events, then injecting **+100** late Standard Class rows into shipping-outcome sequence **0006** (release seq **12**).
- Wrote evaluation **ground truth** under `ground_truth/` (not for runtime detector features).
- Indexed both profiles in `data/batches/events/profiles.json`.

### Results

| Metric | Before (clean) | After (anomaly) |
|---|---:|---:|
| Batch rows | 1,000 | 1,000 |
| Late records | 582 | **682** |
| Late rate | 58.20% | **68.20%** (+10.00 pp) |
| Standard Class rows | 605 | 605 |
| Standard Class late | 244 | **344** |

| Check | Result |
|---|---|
| Target batch | `transactions_shipping_outcome_2015-02-02_0006` |
| Target release_seq | 12 |
| Flips | 100 (deterministic by `order_item_id`) |
| Clean checksum unchanged | Yes |
| Anomaly checksum differs | Yes |

Aligned with project-plan fixture intent (~100 extra late Standard Class records on an early outcome batch).

### Reasoning

- Day 8/9 need a **known** business anomaly: late rate jumps when that batch is released.
- Keeping a separate profile preserves a clean baseline for A/B replay.
- Ground truth is for pytest/eval only — detectors must use observed KPIs/baselines, not the flip list.
- Hardlink copy keeps disk cost down; mutated batch breaks the hardlink so clean stays intact.

### Commands

```bash
./pipelines/replay/run_build_anomaly_profiles.sh --force

# Later: replay the anomaly profile
./pipelines/replay/run_replay_checkpoint.sh \
  --events-dir data/batches/events/anomaly_delay_spike \
  --incoming-dir data/batches/incoming/anomaly_delay_spike \
  status
```

### Run capture

- `reports/day2/runs/day2_anomaly_profiles_run.txt`
- `reports/day2/runs/day2_anomaly_profiles_summary.json`
- `reports/day2/runs/day2_anomaly_profiles_report.md`

---

## 7. Day 2 done criteria

| Criterion | Status | How we know |
|---|---|---|
| Chronological ~1k batches | Met | 181 batches, 180,519 rows from Bronze |
| Order / outcome separation | Met | 362-step schedule; order payloads leak-check PASS |
| Restartable watermark | Met | Demo: stop at 3, resume 4–5 |
| Clean + anomaly profiles | Met | Spike +100 late on outcome 0006 / seq 12 |
| Release N then N+1 without future leakage at order time | Met | Releaser + order schema exclusions |

---

## 8. End-to-end mental model (after Day 2)

```text
Render Bronze (Day 1 seed)
        │
        ▼
data/batches/clean/                    # 2.1 full-row chronological slices
        │
        ▼
data/batches/events/clean/             # 2.2 order + outcome + release_schedule
        │
        ├─► checkpoint / next          # 2.3 restartable release → incoming/
        │
        └─► anomaly_delay_spike/       # 2.4 same schedule + spiked batch 0006
```

Day 3 ingest/quality is complete — see [`../day3/Day3_Build_Report.md`](../day3/Day3_Build_Report.md).

---

## 9. Artifact index

### Scripts

| Script | Role |
|---|---|
| `pipelines/replay/run_split_batches.sh` | 2.1 |
| `pipelines/replay/run_split_order_outcome.sh` | 2.2 |
| `pipelines/replay/run_replay_checkpoint.sh` | 2.3 |
| `pipelines/replay/run_build_anomaly_profiles.sh` | 2.4 |

### Data

| Path | Role |
|---|---|
| `data/batches/clean/` | 2.1 transaction batches |
| `data/batches/events/clean/` | 2.2–2.3 clean event profile |
| `data/batches/events/anomaly_delay_spike/` | 2.4 anomaly profile |
| `data/batches/events/profiles.json` | Profile index |
| `data/batches/incoming/clean/` | Released payloads (2.3 demo) |

### Reports

| Path | Role |
|---|---|
| `reports/day2/Day2_Build_Report.md` | This document |
| `reports/index.html` | Tabbed reports hub |
| `reports/build_progress.html` | Tabbed Day 1–2 progress |
| `reports/day2/runs/day2_order_outcome_split_*` | 2.2 run capture |
| `reports/day2/runs/day2_checkpoint_watermark_*` | 2.3 run capture |
| `reports/day2/runs/day2_anomaly_profiles_*` | 2.4 run capture |

---

## 10. Explicitly out of Day 2 (next)

- Idempotent per-batch Bronze ingest + quarantine → **Day 3** (done — see Day 3 report)
- Silver typing / validation rules → **Day 3** (done)
- Gold KPI refresh after each release → **Day 4**
- Timer-driven orchestration → **Day 5**
- Runtime anomaly detector consuming spiked profile → **Day 8**
