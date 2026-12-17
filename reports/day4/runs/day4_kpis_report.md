# Day 4.2 — Gold KPIs by market/mode

**Status:** Done  
**Command:** `./pipelines/gold/run_build_gold.sh`  
**Formulas:** `docs/Day1_KPI_Catalog_v0.md`

## Tables

| Table | Grain | Rows |
|---|---|---|
| `gold.kpi_totals` | Current snapshot | 1 |
| `gold.kpi_by_market_mode` | market × shipping_mode | 4 |

## Totals (demo Silver)

| KPI | Value |
|---|---|
| orders | 1,019 |
| units | 6,668 |
| revenue | 532,993.52 |
| profit | 63,179.56 |
| late_shipping_rate | 49.65% (993 / 2,000) |

## By market × mode

| Market | Mode | Orders | Revenue | Profit | Late rate |
|---|---|---:|---:|---:|---:|
| LATAM | First Class | 124 | 61,074.67 | 7,484.17 | 95.65% |
| LATAM | Same Day | 52 | 28,663.61 | 2,170.23 | 54.08% |
| LATAM | Second Class | 209 | 108,723.20 | 12,024.48 | 76.24% |
| LATAM | Standard Class | 634 | 334,532.04 | 41,500.68 | 32.07% |

Slice additive metrics sum to totals. Totals match Silver.

## Notes

- Commercial measures (`units` / `revenue` / `profit`) sum at **item** grain.
- `orders` = `COUNT(DISTINCT order_id)`.
- Late rate joins outcomes → `fact_orders` for market; v0 denominator = all outcome rows.
