# Day 3.2 — Silver typing / standardization run

Captured: `2026-12-16T01:05:20Z`

## Demo intent

Publish all accepted Bronze batches into typed Silver, then re-run `--all` and confirm no duplicate rows.

## Command sequence

1. `./pipelines/silver/run_build_silver.sh --all`
2. `./pipelines/silver/run_build_silver.sh --all`

## Results

| Step | Result |
|---|---|
| 1 First publish | **5 published**, 0 skipped |
| 2 Retry | **5 skipped** (`already_published`) |

### Final Silver counts

| Table | Rows |
|---|---|
| `silver.publish_batches` | 5 |
| `silver.order_events` | 3,000 |
| `silver.shipping_outcomes` | 2,000 |

### Typed metrics (incoming slice only)

| Metric | Value |
|---|---|
| units | 6,668 |
| revenue | 532,993.52 |
| profit | 63,179.56 |
| late_rate | 0.4965 (993 / 2,000) |
| null_key_count | 0 across all batches |

## Typing rules (v0)

- Dates → timestamp (`1/1/2015 0:00` style)
- IDs / qty / day counts → int; money → numeric
- Trim text; empty → NULL
- Canonical `order_profit` from `order_profit_per_order`
- `late_delivery_risk` → boolean
- Cast failures → NULL (quarantine = Day 3.3)

## Artifacts

- Run log: `reports/day3/runs/day3_silver_typing_run.txt`
- Summary JSON: `reports/day3/runs/day3_silver_typing_summary.json`
- DDL: `pipelines/silver/001_silver_typed.sql`
- Builder: `pipelines/silver/build_silver.py`
