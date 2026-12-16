# Day 3.1 — Idempotent Bronze batch ingest run

Captured: `2026-12-15T13:06:53Z`

## Demo intent

Replace one accepted batch, retry the same `batch_id` (must skip), then run `--all` and confirm row counts do not grow.

## Command sequence

1. `./pipelines/ingestion/run_ingest_bronze_batch.sh --replace --batch-id transactions_order_2015-01-01_0001`
2. `./pipelines/ingestion/run_ingest_bronze_batch.sh --batch-id transactions_order_2015-01-01_0001`
3. `./pipelines/ingestion/run_ingest_bronze_batch.sh --all`

## Results

| Step | Result |
|---|---|
| 1 Replace | **replaced** 1,000 rows |
| 2 Retry same `batch_id` | **skipped** (`already_accepted`, live_rows=1,000) |
| 3 `--all` | **0** loaded, **5** skipped |

### Final Bronze batch counts

| Table | Rows |
|---|---|
| `bronze.ingest_batches` | 5 |
| `bronze.order_events` | 3,000 |
| `bronze.shipping_outcomes` | 2,000 |

Each of the 5 incoming `batch_id`s has exactly **1,000** live rows after the full sequence.

## Idempotency evidence

- Retry after replace did not add a second copy of `transactions_order_2015-01-01_0001`.
- `--all` left totals unchanged at 3,000 order + 2,000 outcome rows.

## Artifacts

- Run log: `reports/day3/runs/day3_bronze_batch_ingest_run.txt`
- Summary JSON: `reports/day3/runs/day3_bronze_batch_ingest_summary.json`
- DDL: `pipelines/ingestion/002_bronze_batch.sql`
- Loader: `pipelines/ingestion/ingest_bronze_batch.py`
