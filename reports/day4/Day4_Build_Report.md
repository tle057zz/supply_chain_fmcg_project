# Day 4 — Gold warehouse (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 4 tab).

**Status:** Complete (4.1–4.4)  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 4  
**Done when:** KPI numbers match reference queries.

---

## 1. Goal

Turn validated Silver into a dimensional Gold model, then publish reconciled shipping/commercial KPIs with a freshness snapshot for the UI.

```text
silver.order_events / shipping_outcomes
  → gold dims (date, product, shipping, market)
  → gold facts (orders, order_items, shipping_outcomes)
  → gold KPI tables (Day 4.2)
  → reconcile vs Silver / catalog
  → gold.current_snapshot (UI freshness)
```

### Gold layer diagram

[![Validated Silver events feed Gold dimensions and facts. Gold facts produce KPI totals and market-by-mode slices. The KPI tables and publish ledger feed current_snapshot for UI freshness.](../assets/gold-layer.svg)](../assets/gold-layer.svg)

| Table | One row = |
|---|---|
| `dim_date` | calendar day |
| `dim_product` | product card |
| `dim_shipping_mode` | mode code |
| `dim_market_region` | market + region |
| `fact_orders` | one order (rolled-up items) |
| `fact_order_items` | one line |
| `fact_shipping_outcomes` | one line outcome |
| `kpi_totals` | current snapshot totals |
| `kpi_by_market_mode` | market × shipping_mode |
| `publish_runs` / `current_snapshot` | one Silver fingerprint publish + UI freshness |

---

## 2. Task status overview

| Task | Title | Status | Primary artifacts |
|---|---|---|---|
| 4.1 | Dim/fact basics | Done | `pipelines/gold/*`, `gold.dim_*` / `gold.fact_*` |
| 4.2 | Gold KPIs by market/mode | Done | `gold.kpi_totals` / `kpi_by_market_mode` |
| 4.3 | Reconcile vs Silver/source | Done (pipeline + catalog gates PASS) | `pipelines/gold/reconcile_gold.py` |
| 4.4 | Snapshot timestamp for UI | Done | `gold.current_snapshot`, `docs/Day4_Snapshot_Contract_v0.md` |

---

## 3. Day 4.1 — Dim/fact basics

### What we did

- DDL: `pipelines/gold/001_gold_dims_facts.sql`
- Builder: `pipelines/gold/build_gold.py`
- Runner: `./pipelines/gold/run_build_gold.sh`
- Ledger: `gold.publish_runs` keyed by `silver_fingerprint`
- Same fingerprint → skip; `--replace` truncates dims/facts and upserts the ledger

### Results (Silver demo: 5 published batches)

| Table | Rows |
|---|---|
| `gold.dim_date` | 18 |
| `gold.dim_product` | 54 |
| `gold.dim_shipping_mode` | 4 |
| `gold.dim_market_region` | 3 |
| `gold.fact_orders` | 1,019 |
| `gold.fact_order_items` | 3,000 |
| `gold.fact_shipping_outcomes` | 2,000 |

Order fact rollup: units **6,668** · revenue **532,993.52** · profit **63,179.56**  
Outcome late rate: **49.65%** (993 / 2,000)

### Commands

```bash
./pipelines/gold/run_build_gold.sh
./pipelines/gold/run_build_gold.sh --replace
./pipelines/gold/run_build_gold.sh --dry-run
```

### Run capture

- `reports/day4/runs/day4_dims_facts_run.txt`
- `reports/day4/runs/day4_dims_facts_summary.json`
- `reports/day4/runs/day4_dims_facts_report.md`

---

## 4. Day 4.2 — Gold KPIs by market/mode

### What we did

- DDL: `pipelines/gold/002_gold_kpis.sql`
- Same builder: `./pipelines/gold/run_build_gold.sh` (dims/facts then KPIs)
- `gold.kpi_totals` — catalog totals for the current snapshot
- `gold.kpi_by_market_mode` — orders / units / revenue / profit / late rate

### Results (demo Silver)

| KPI | Total |
|---|---|
| orders | 1,019 |
| units | 6,668 |
| revenue | 532,993.52 |
| profit | 63,179.56 |
| late_shipping_rate | 49.65% (993 / 2,000) |

4 market×mode rows (LATAM × 4 shipping modes). Slice sums match totals; totals match Silver.

### Run capture

- `reports/day4/runs/day4_kpis_run.txt`
- `reports/day4/runs/day4_kpis_summary.json`
- `reports/day4/runs/day4_kpis_report.md`

---

## 5. Day 4.3 — Reconcile vs Silver / source

### What we did

- Checker: `pipelines/gold/reconcile_gold.py`
- Runner: `./pipelines/gold/run_reconcile_gold.sh`
- **pipeline gate:** Gold facts + `kpi_totals` ↔ Silver; slices ↔ totals
- **catalog gate:** `bronze.order_items` ↔ Day 1 KPI catalog full-history refs
- Exit code non-zero on hard failures; `--json` for machine capture

### Results

| Gate | Result |
|---|---|
| pipeline | **PASS** (demo Silver 3,000 / 2,000 → Gold KPIs match) |
| catalog | **PASS** (65,752 / 384,079 / 33,054,402.38 / 3,966,902.97 / 54.83%) |

Gold demo order count (1,019) correctly differs from catalog (65,752) until all batches publish — documented as a scope note, not a failure.

### Commands

```bash
./pipelines/gold/run_reconcile_gold.sh
./pipelines/gold/run_reconcile_gold.sh --scope pipeline
./pipelines/gold/run_reconcile_gold.sh --json
```

### Run capture

- `reports/day4/runs/day4_reconcile_run.txt`
- `reports/day4/runs/day4_reconcile_summary.json`
- `reports/day4/runs/day4_reconcile_report.md`

---

## 6. Day 4.4 — Snapshot timestamp for UI freshness

### What we did

- DDL/view: `pipelines/gold/003_gold_snapshot.sql` → `gold.current_snapshot`
- Contract: `docs/Day4_Snapshot_Contract_v0.md`
- Freshness gate on reconcile: `--scope freshness` (also included in `--scope all`)
- One `snapshot_at` shared by `publish_runs`, `kpi_totals`, and `kpi_by_market_mode`
- KPI catalog open decision #4 marked resolved

### Canonical UI/API read

```sql
SELECT * FROM gold.current_snapshot;
```

### Verify

```bash
./pipelines/gold/run_reconcile_gold.sh --scope freshness
```

### Run capture

- `reports/day4/runs/day4_snapshot_run.txt`
- `reports/day4/runs/day4_snapshot_summary.json`
- `reports/day4/runs/day4_snapshot_report.md`

---

## 7. Day 4 complete — next

- Scheduled DAG / timer (release → ingest → validate → gold) → **Day 5**
- FastAPI that returns `snapshot_at` on KPI payloads → **Day 6**
