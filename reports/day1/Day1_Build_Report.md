# Day 1 — Source + Bronze baseline (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 1 sections as short pages).

**Status:** Complete  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 1  
**Done when:** Bronze tables match source counts; KPI list written.

---

## 1. Goal and why Day 1 exists

Day 1 establishes a **trusted baseline** before any replay, warehouse KPIs, or AI demo work:

1. Know what is in the raw CSVs (grain, dates, keys, PII).
2. Load that data once into Render Postgres Bronze and prove counts match.
3. Lock KPI definitions so later Gold/UI numbers have a reference.
4. Define the batch contract so Day 2+ releases are identifiable and checksummed.

Without Day 1, replay batches and KPIs would be floating: no reconciled source of truth, no metric definitions, no ingest metadata rules.

---

## 2. Tasks completed

| # | Task | Outcome |
|---|---|---|
| 1.1 | Profile 3 CSVs | `docs/Day1_Source_Profile.md`, `reports/source_profile.json` (folder root) |
| 1.2 | Reproducible Bronze on Render | `bronze.order_items` / `access_logs` / `data_dictionary` match expected counts |
| 1.3 | KPI catalog v0 | `docs/Day1_KPI_Catalog_v0.md` |
| 1.4 | Batch contract v0 | `docs/Day1_Batch_Contract_v0.md` |

---

## 3. Source profiling — results and reasoning

### Results

| File | Rows | Columns | Role |
|---|---:|---:|---|
| `DataCoSupplyChainDataset.csv` | 180,519 | 53 | Order-item transactions + shipping outcomes |
| `tokenized_access_logs.csv` | 469,977 | 8 | Website browsing / demand signal |
| `DescriptionDataCoSupplyChain.csv` | 52 | 2 | Data dictionary |

**Transactions (key facts):**

- Grain is **order item**, not order: **65,752** distinct `Order Id` across 180,519 rows.
- Order dates: **2015-01-01 → 2018-01-31** (0 parse failures).
- Shipping dates: **2015-01-03 → 2018-02-06** (0 parse failures).
- Natural item key: `Order Item Id` (100% distinct).
- Late shipping (full history): **98,977 / 180,519 = 54.83%** (`Late_delivery_risk = 1`).

**PII:** customer name/street/zip and lat/long present; emails/passwords masked; access-log `ip` is real IPv4. Source under `data/original/` stays private and unmodified.

### Reasoning

- Profiling first prevents wrong KPI grain (counting CSV rows as orders).
- Date ranges set the replay horizon and show that shipping outcomes **lag** order creation — the core reason Day 2 must split event types.
- PII notes constrain what can be committed or shared in demos.
- Dictionary mismatch (`shipping date` naming) was documented so Bronze/Silver naming stays explicit.

**Commands:**

```bash
./pipelines/profiling/run_profile.sh
```

---

## 4. Bronze load (Render Postgres) — results and reasoning

### Results (expected / verified counts)

| Bronze table | Expected rows |
|---|---:|
| `bronze.order_items` | 180,519 |
| `bronze.access_logs` | 469,977 |
| `bronze.data_dictionary` | 52 |

- Loader: `pipelines/ingestion/load_bronze_render.py` (credentials in gitignored `.db_env`).
- Spot-check: `pipelines/ingestion/check_bronze_render.py`.
- DDL keeps values as **text** (`001_bronze_raw.sql`) so the first load matches CSV bytes; typing is deferred to Silver (Day 3+).
- Re-running the loader **replaces** tables (no double-counting).

### Reasoning

- A one-shot full load answers: “Is the warehouse seed complete and reconciliable?”
- This seed is **not** the scheduled demo feed. Day 1 Bronze = baseline; Day 2 batches = simulated incremental arrivals.
- External Render URL + TLS keeps the team on a shared DB without committing secrets.

**Commands:**

```bash
python3 pipelines/ingestion/load_bronze_render.py
python3 pipelines/ingestion/check_bronze_render.py
```

---

## 5. KPI catalog v0 — results and reasoning

### Results (full-history reference totals)

| KPI ID | Name | Formula (v0) | Reference |
|---|---|---|---:|
| `orders` | Distinct orders | `COUNT(DISTINCT order_id)` | 65,752 |
| `units` | Units ordered | `SUM(order_item_quantity)` | 384,079 |
| `revenue` | Net revenue | `SUM(order_item_total)` | 33,054,402.38 |
| `profit` | Profit | `SUM(order_profit_per_order)` | 3,966,902.97 |
| `late_shipping_rate` | Late shipping rate | late items / items | 54.83% |

### Reasoning

- Catalog exists so Gold/UI/AI all cite the **same** definitions.
- Net revenue uses `Order Item Total`, not `Sales` (gross vs net confusion documented in the catalog).
- Distinct orders must use `Order Id`, never row count.
- Late rate is an **outcome** metric — it must only move when shipping outcomes are known (ties to Day 2 leakage rules).

**Artifact:** `docs/Day1_KPI_Catalog_v0.md`

---

## 6. Batch contract v0 — results and reasoning

### Results (contract contents)

Every future released chunk must carry:

- `batch_id`, `source_name`, `schema_version`
- `checksum` (`sha256:` + payload bytes)
- `row_count`, `event_time_start` / `event_time_end`
- `ingestion_time` (wall clock at Bronze accept)
- `event_type` (`order` | `shipping_outcome` | `access_log`)
- `replay_profile` (`clean` | `anomaly_*`)

Also defined:

- Two clocks: **event time** (business) vs **ingestion time** (ops/freshness).
- Order vs shipping-outcome separation rules (no future outcomes on order events).
- Accept/reject gate for Day 3 ingest.

### Reasoning

- Without a contract, Day 2 file splits and Day 3 idempotent ingest would invent metadata ad hoc.
- Checksums make “same batch twice” detectable.
- Explicit order/outcome rules encode the no-leakage product requirement from the project plan.

**Artifact:** `docs/Day1_Batch_Contract_v0.md`

---

## 7. Day 1 done criteria

| Criterion | Status |
|---|---|
| Bronze counts match source | Met (180,519 / 469,977 / 52) |
| KPI list written | Met (`Day1_KPI_Catalog_v0.md`) |
| Source profile + PII notes | Met |
| Batch contract drafted | Met |

---

## 8. Artifact index

| Artifact | Path |
|---|---|
| Source profile (md) | `docs/Day1_Source_Profile.md` |
| Source profile (json) | `reports/source_profile.json` (folder root) |
| Intro HTML (profile section) | `reports/01-project-introduction-and-data-source.html` |
| Tabbed hub | `reports/index.html` |
| This markdown | `reports/day1/Day1_Build_Report.md` |
| KPI catalog | `docs/Day1_KPI_Catalog_v0.md` |
| Batch contract | `docs/Day1_Batch_Contract_v0.md` |
| Bronze DDL / loader | `pipelines/ingestion/` |

---

## 9. What Day 1 deliberately left for later

- Chronological batch files and watermarks → **Day 2**
- Per-batch idempotent ingest, Silver, quarantine → **Day 3**
- Gold dims/facts and reconciled KPI publishes → **Day 4**
