# Day 5.1–5.4 — Run-once, auto-recover, schedule + proof

From the repository root, use Python 3 with `psycopg2` (`python3 -m pip install psycopg2-binary` in your virtual environment if needed). The runner uses the existing database config at `pipelines/ingestion/.db_env`, with an `External Database URL: …` line. Use `--env-file` to target a different warehouse.

The demo runner defaults to the delay-spike profile. Align that checkpoint to the warehouse before the first Day 10 tick. The scripted path through the spike is `docs/Day10_Demo_Path.md`.

```bash
./orchestration/run_prepare_demo_replay.sh
./pipelines/replay/run_replay_checkpoint.sh \
  --events-dir data/batches/events/anomaly_delay_spike \
  --incoming-dir data/batches/incoming/anomaly_delay_spike \
  --profile anomaly_delay_spike \
  status
```

The clean profile stays available:

```bash
./pipelines/replay/run_replay_checkpoint.sh status
python3 -m orchestration.run_once --profile clean
```

If you don't have an event schedule yet, build it with `./pipelines/replay/run_split_order_outcome.sh` from the Day 2 source batches. If the checkpoint already shows releases made outside this runner, finish processing any outstanding batches in release order in the target warehouse before starting. The replay watermark tracks release, not Gold completion. Use a matching checkpoint, incoming directory, and warehouse; pairing a checkpoint that has already advanced with a fresh warehouse would omit earlier batches.

## Manual run (Day 5.1)

```bash
python3 -m orchestration.run_once
```

One invocation releases one batch from `data/batches/events/anomaly_delay_spike/` into `data/batches/incoming/anomaly_delay_spike/`, ingests that batch into Bronze, validates or quarantines its rows in Silver, rebuilds Gold from validated Silver, and runs both the `pipeline` and `freshness` reconciliation gates. The Day 1 `catalog` gate is a separate baseline check. At the end of the schedule the runner exits successfully without reprocessing the last batch. Pass `--profile clean` for the unmodified replay. For an isolated replay, pass `--events-dir`, `--incoming-dir`, and `--env-file` together.

## Auto-recover (Day 5.2)

The runner records which batch is pending **before** release can advance the watermark. If any later stage fails, the next invocation with the **same** `--events-dir`, `--incoming-dir`, and `--env-file` finishes that pending batch first and does **not** release the next schedule step. You do not need `--resume` for recovery; `--resume` remains as an optional alias and errors only when nothing is pending.

```bash
python3 -m orchestration.run_once
```

Overlapping runs on the same schedule are rejected via `run_once.lock`.

## Schedule + run history (Day 5.3)

The timer calls the same `execute_run` path as the manual command:

```bash
# Demo: two ticks, 5 seconds apart
./orchestration/run_schedule.sh --ticks 2 --interval-seconds 5

# Continuous demo cadence (every 5 minutes)
./orchestration/run_schedule.sh --interval-seconds 300
```

Each tick appends one JSON line to `data/batches/events/anomaly_delay_spike/run_history.jsonl` (override with `--history`) with `status`, `batch_id`, `release_seq`, `recovered`, stage results, Silver accepted/quarantined counts when available, Gold `snapshot_at`, watermark, and any error. Failed ticks stay in history; the next tick auto-recovers the pending batch before releasing another.

```bash
# Tail history
python3 -c 'from pathlib import Path; print(Path("data/batches/events/anomaly_delay_spike/run_history.jsonl").read_text())'
```

Use the runner/scheduler as the sole writer for its replay checkpoint: don't run Day 2 `next` or `reset` against it while a tick is active or a batch is pending.

To confirm publication, read `SELECT * FROM gold.current_snapshot;` in the same warehouse. Local verification (requires `initdb` / `pg_ctl` on `PATH`):

```bash
SUPPLYCHAINIQ_TEST_POSTGRES=1 python3 -m unittest discover -s tests -v
```

## Proof (Day 5.4)

Run the disposable-Postgres proof (synthetic batches only; does not advance the demo checkpoint):

```bash
./orchestration/run_prove_day5.sh
```

It runs two unattended schedule ticks, then forces a Silver failure after release and confirms the next tick recovers the same batch with no duplicate Bronze rows. Captures land in `reports/day5/runs/`.
