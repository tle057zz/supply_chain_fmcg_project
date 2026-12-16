# Day 3.3 — Validation + quarantine run

Captured: `2026-12-16T01:24:49Z`

## Demo intent

1. Validate clean incoming batches → **0** quarantine.  
2. Inject in-memory DQ violations on one order batch → bad rows quarantine, good rows stay.  
3. Reconcile `accepted + quarantined = bronze row_count`.  
4. Restore the batch clean for Day 4.

## Command sequence

1. `./pipelines/silver/run_build_silver.sh --replace --all`
2. `./pipelines/silver/run_build_silver.sh --replace --batch-id transactions_order_2015-01-01_0001 --inject-violations`
3. `./pipelines/silver/run_build_silver.sh --replace --batch-id transactions_order_2015-01-01_0001`

## Results

| Step | Result |
|---|---|
| 1 Clean `--all` | 5,000 accepted, **0** quarantined |
| 2 Inject demo | **995** accepted + **5** quarantined = 1,000 |
| 4 Restore | 1,000 accepted, quarantine cleared |

### Quarantine reasons (step 2)

| Reason | Count |
|---|---|
| `missing_order_id` | 1 |
| `missing_order_item_id` | 1 |
| `negative_quantity` | 1 |
| `missing_or_invalid_order_date` | 1 |
| `duplicate_order_item_id_in_batch` | 1 |

`--inject-violations` mutates rows **in memory only**; Bronze is unchanged.

## Final clean state

| Table | Rows |
|---|---|
| `silver.order_events` | 3,000 |
| `silver.shipping_outcomes` | 2,000 |
| `silver.quarantine` | 0 |

## Artifacts

- Run log: `reports/day3/runs/day3_quarantine_run.txt`
- Summary JSON: `reports/day3/runs/day3_quarantine_summary.json`
- DDL: `pipelines/silver/002_silver_quarantine.sql`
- Rules: `pipelines/silver/validate_rules.py`
