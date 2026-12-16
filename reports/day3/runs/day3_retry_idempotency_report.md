# Day 3.4 — Retry does not duplicate

Captured: `2026-12-16T05:17:00Z`

## Demo intent

Re-run Bronze and Silver ingest/publish for the same `batch_id`s twice each. Row counts must not grow.

## Command sequence

1. Baseline snapshot  
2. `./pipelines/ingestion/run_ingest_bronze_batch.sh --all`  
3. Same Bronze `--all` again  
4. `./pipelines/silver/run_build_silver.sh --all`  
5. Same Silver `--all` again  
6. Final snapshot  

## Results

| Layer | Retry 1 | Retry 2 |
|---|---|---|
| Bronze | **5 skipped** | **5 skipped** |
| Silver | **5 skipped** | **5 skipped** |

### Counts (baseline = final)

| Table | Rows |
|---|---|
| `bronze.order_events` | 3,000 |
| `bronze.shipping_outcomes` | 2,000 |
| `silver.order_events` | 3,000 |
| `silver.shipping_outcomes` | 2,000 |
| `silver.quarantine` | 0 |

Each of the 5 `batch_id`s still has exactly **1,000** rows in Bronze and Silver.

## How retry is safe

- Bronze: `bronze.ingest_batches` PK on `batch_id` → same checksum = skip  
- Silver: `silver.publish_batches` PK on `batch_id` → same bronze checksum = skip  

## Artifacts

- Run log: `reports/day3/runs/day3_retry_idempotency_run.txt`
- Summary JSON: `reports/day3/runs/day3_retry_idempotency_summary.json`
