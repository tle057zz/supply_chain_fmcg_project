# Day 4.1 — Gold dim/fact basics

**Status:** Done  
**Command:** `./pipelines/gold/run_build_gold.sh`  
**Source:** validated `silver.order_events` / `silver.shipping_outcomes`

## Tables

| Table | Grain | Rows (current Silver demo) |
|---|---|---|
| `gold.dim_date` | Calendar day | 18 |
| `gold.dim_product` | `product_card_id` | 54 |
| `gold.dim_shipping_mode` | Shipping mode | 4 |
| `gold.dim_market_region` | Market + region | 3 |
| `gold.fact_orders` | One order | 1,019 |
| `gold.fact_order_items` | One order item | 3,000 |
| `gold.fact_shipping_outcomes` | One outcome item | 2,000 |
| `gold.publish_runs` | One Silver fingerprint | 1 |

## Behavior

- Rebuilds from full Silver (not per-batch yet).
- Same `silver_fingerprint` → **skip**; `--replace` rebuilds and upserts the ledger row.
- `snapshot_at` recorded on `gold.publish_runs` for UI freshness later.

## Reconcile vs Silver

Order items, distinct orders, outcomes, units, revenue, and profit all match Silver. No orphan product / date / order FKs on the demo load.

## Next (Day 4.2+)

Gold KPI publish (orders, revenue, profit, late rate by market/mode) + reconcile to catalog references.
