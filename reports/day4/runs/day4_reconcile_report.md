# Day 4.3 — Reconcile Gold vs Silver / source

**Status:** Done (PASS 2/2 gates)  
**Command:** `./pipelines/gold/run_reconcile_gold.sh`  
**Catalog:** `docs/Day1_KPI_Catalog_v0.md`

## Gates

| Gate | Meaning | Result |
|---|---|---|
| **pipeline** | Gold facts + `kpi_totals` match validated Silver; market×mode slices sum to totals | **PASS** |
| **catalog** | Day 1 `bronze.order_items` seed matches full-history catalog refs | **PASS** |

## Pipeline (demo Silver → Gold)

| Check | Gold | Silver |
|---|---:|---:|
| order items | 3,000 | 3,000 |
| orders | 1,019 | 1,019 |
| units | 6,668 | 6,668 |
| revenue | 532,993.52 | 532,993.52 |
| profit | 63,179.56 | 63,179.56 |
| outcomes / late | 2,000 / 993 | 2,000 / 993 |
| late rate | 0.4965 | 0.4965 |

Slice sums (4 market×mode rows) match `kpi_totals` for orders, units, revenue, profit, outcomes, late.

**Scope note:** Gold orders **1,019** ≠ catalog **65,752** — expected until all transaction batches publish through Silver→Gold. Pipeline gate uses Silver as the reference for the current replay path.

## Catalog (Bronze seed ↔ Day 1 refs)

| KPI | Bronze | Catalog |
|---|---:|---:|
| orders | 65,752 | 65,752 |
| units | 384,079 | 384,079 |
| revenue | ≈ 33,054,402.38 | 33,054,402.38 |
| profit | ≈ 3,966,902.97 | 3,966,902.97 |
| late / rows | 98,977 / 180,519 | 98,977 / 180,519 |
| late rate | ≈ 0.5483 | 0.5483 |

## Commands

```bash
./pipelines/gold/run_reconcile_gold.sh
./pipelines/gold/run_reconcile_gold.sh --scope pipeline
./pipelines/gold/run_reconcile_gold.sh --scope catalog
./pipelines/gold/run_reconcile_gold.sh --json
```
