# Day 2.2 — Order / shipping-outcome split run

> Full Day 2 write-up (all tasks + reasoning): [`../Day2_Build_Report.md`](../Day2_Build_Report.md)

Captured: `2026-12-12T11:41:50Z`  
Command: `./pipelines/replay/run_split_order_outcome.sh --force`

## Results

| Metric | Value |
|---|---|
| Source rows | 180,519 |
| Order events | 180,519 |
| Outcome events | 180,519 |
| Order batches | 181 |
| Outcome batches | 181 |
| Release steps | 362 |
| Total event rows | 361,038 |
| Order time range | 2015-01-01T00:00:00 → 2018-01-31T23:38:00 |
| Outcome time range | 2015-01-03T00:00:00 → 2018-02-06T22:14:00 |
| Leakage check | PASS |

## Excluded from order batches (no future leakage)

`shipping_date`, `days_for_shipping_real`, `delivery_status`, `late_delivery_risk`

## Batch IDs

- First order: `transactions_order_2015-01-01_0001`
- Last order: `transactions_order_2018-01-24_0181`
- First outcome: `transactions_shipping_outcome_2015-01-03_0001`
- Last outcome: `transactions_shipping_outcome_2018-01-28_0181`

## Artifacts

- Run log: `reports/day2/runs/day2_order_outcome_split_run.txt`
- Summary JSON: `reports/day2/runs/day2_order_outcome_split_summary.json`
- Manifest: `data/batches/events/clean/manifest.json`
- Release schedule: `data/batches/events/clean/release_schedule.json`
