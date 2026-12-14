# Day 2.3 — Checkpoint / watermark run

> Full Day 2 write-up (all tasks + reasoning): [`../Day2_Build_Report.md`](../Day2_Build_Report.md)

Captured: `2026-12-12T12:06:24Z`

## Demo intent

Release 3 steps, stop, then resume 2 more from persisted checkpoint to prove restartability without redoing prior batches.

## Command sequence

1. `reset --to-seq 0 --clear-incoming`
2. `status`
3. `next --dry-run`
4. `next --count 3`
5. `status` (stop point)
6. `next --count 2` (resume)
7. `status`

## Results after demo

| Field | Value |
|---|---|
| last_release_seq | 5 / 362 |
| last_batch_id | `transactions_order_2015-01-12_0003` |
| watermark | `2015-01-18T14:51:00` |
| released_count | 5 |
| status | ready |
| incoming CSV payloads | 5 |

## Restartability evidence

- After 3 releases, checkpoint persisted at seq **3**.
- Resume released seq **4–5** without re-releasing 1–3.
- Final watermark: `2015-01-18T14:51:00`.

## Artifacts

- Run log: `reports/day2/runs/day2_checkpoint_watermark_run.txt`
- Summary JSON: `reports/day2/runs/day2_checkpoint_watermark_summary.json`
- Checkpoint: `data/batches/events/clean/checkpoint.json`
- History: `data/batches/events/clean/release_history.jsonl`
- Incoming: `data/batches/incoming/clean/`
