# Day 3 — Ingestion + data quality (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 3 sections).

**Status:** Complete (3.1–3.4)  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 3  
**Done when:** Bad rows quarantined; good rows land once; counts reconcile.

---

## 1. Goal and why Day 3 exists

Day 2 put checksummed order/outcome batches into `data/batches/incoming/`. Day 3 turns that folder into warehouse tables:

```text
incoming/*.csv + *.release.json
  → Bronze (idempotent by batch_id)
  → Silver (type + validate)
  → quarantine invalid rows
  → retry safely (no duplicates)
```

Without Day 3, Gold KPIs would either re-read raw CSVs or double-count on every pipeline retry.

### Bronze → Silver layer diagram

[![Incoming batches checksum-gated into Bronze, then typed/validated into Silver with quarantine.](../assets/bronze-silver-layer.svg)](../assets/bronze-silver-layer.svg)

| Layer | Role | Key tables |
|---|---|---|
| Incoming | Released batch payloads + receipts | `data/batches/incoming/` |
| Bronze | Raw immutable ingest (text), ledger by `batch_id` | `ingest_batches`, `order_events`, `shipping_outcomes` |
| Silver | Typed + validated; invalid rows quarantined | `order_events`, `shipping_outcomes`, `publish_batches`, `quarantine` |

---

## 2. Task status overview

| Task | Title | Status | Primary artifacts |
|---|---|---|---|
| 3.1 | Idempotent Bronze ingest | Done | `bronze.ingest_batches` / `order_events` / `shipping_outcomes` |
| 3.2 | Silver typing / standardization | Done | `silver.order_events` / `shipping_outcomes` |
| 3.3 | Validation + quarantine | Done | `silver.quarantine` + reason codes |
| 3.4 | Retry does not duplicate | Done | Bronze + Silver `--all`×2 captures |

---

## 3. Day 3.1 — Idempotent Bronze batch ingest

### What we did

- DDL: `pipelines/ingestion/002_bronze_batch.sql`
- Loader: `pipelines/ingestion/ingest_bronze_batch.py`
- Runner: `./pipelines/ingestion/run_ingest_bronze_batch.sh`
- Reads `data/batches/incoming/clean/` (`*.csv` + `*.release.json`)
- Verifies checksum + row_count + schema before load
- Ledger PK: `bronze.ingest_batches(batch_id)` — same checksum → **skip**
- Day 1 seed tables (`bronze.order_items`, etc.) left untouched

### Results (incoming clean profile — 5 released batches)

| Table | Rows |
|---|---|
| `bronze.ingest_batches` | 5 |
| `bronze.order_events` | 3,000 |
| `bronze.shipping_outcomes` | 2,000 |

### How we prevent duplicates on retry (interview map)

| Mechanism | Used? | What we did |
|---|---|---|
| Primary keys / unique constraints | Partially | PK on `batch_id` in the ledger; payload tables are not unique on `order_item_id` |
| UPSERT | No | Skip if already accepted; `--replace` = delete then insert |
| Staging tables | Yes | COPY into a temp table, then `INSERT … SELECT` with `batch_id` |
| Deduplication (source rows) | No | Gate on whole-batch identity, not row scrubbing |
| Deterministic transforms | Later | Bronze keeps text; typing is Silver (3.2) |

**Main guard:** same `batch_id` + same checksum → `already_accepted` / no append.

### Commands

```bash
./pipelines/ingestion/run_ingest_bronze_batch.sh --batch-id transactions_order_2015-01-01_0001
./pipelines/ingestion/run_ingest_bronze_batch.sh --all
./pipelines/ingestion/run_ingest_bronze_batch.sh --replace --batch-id <id>
```

### Run capture

- `reports/day3/runs/day3_bronze_batch_ingest_run.txt`
- `reports/day3/runs/day3_bronze_batch_ingest_summary.json`
- `reports/day3/runs/day3_bronze_batch_ingest_report.md`

---

## 4. Day 3.2 — Silver typing / standardization

### What we did

- DDL: `pipelines/silver/001_silver_typed.sql`
- Builder: `pipelines/silver/build_silver.py`
- Runner: `./pipelines/silver/run_build_silver.sh`
- Reads accepted Bronze batches → typed Silver tables
- Ledger: `silver.publish_batches` (skip when bronze checksum unchanged)

### Typing rules (v0)

- Parse DataCo dates (`1/1/2015 0:00` → timestamp)
- Cast IDs / qty / day counts; money → numeric
- Trim text; empty → NULL
- Canonical `order_profit` from `order_profit_per_order`
- `late_delivery_risk` → boolean

### Results

| Step | Result |
|---|---|
| First `--all` | 5 published |
| Second `--all` | 5 skipped |
| `silver.order_events` | 3,000 |
| `silver.shipping_outcomes` | 2,000 |
| Slice metrics | units 6,668 · revenue 532,993.52 · profit 63,179.56 · late_rate 0.4965 |

### Commands

```bash
./pipelines/silver/run_build_silver.sh --all
./pipelines/silver/run_build_silver.sh --batch-id <id> --replace
```

### Run capture

- `reports/day3/runs/day3_silver_typing_*`

---

## 5. Day 3.3 — Validation + quarantine

### What we did

- DDL: `pipelines/silver/002_silver_quarantine.sql`
- Rules: `pipelines/silver/validate_rules.py`
- Publish path splits rows: valid → Silver event tables; invalid → `silver.quarantine` with `reason_codes`
- Ledger tracks `accepted_count` / `quarantined_count` (must sum to Bronze `row_count`)
- `--inject-violations` mutates an order batch **in memory only** to prove quarantine (Bronze unchanged)

### Validation rules (v0)

**Orders:** missing item/order id, bad/missing order date, missing/invalid qty, negative qty, missing total, duplicate `order_item_id` in batch (first wins).

**Outcomes:** missing item/order id, bad/missing shipping date, missing/invalid late flag, duplicate item id in batch.

### Results

| Step | Result |
|---|---|
| Clean `--replace --all` | 5,000 accepted, **0** quarantined |
| Inject on `…_0001` | **995** accepted + **5** quarantined = 1,000 |
| Restore without inject | Clean again (3,000 / 2,000 / quarantine 0) |

Injected reason codes (1 each): `missing_order_id`, `missing_order_item_id`, `negative_quantity`, `missing_or_invalid_order_date`, `duplicate_order_item_id_in_batch`.

### Commands

```bash
./pipelines/silver/run_build_silver.sh --replace --all
./pipelines/silver/run_build_silver.sh --replace --batch-id transactions_order_2015-01-01_0001 --inject-violations
./pipelines/silver/run_build_silver.sh --replace --batch-id transactions_order_2015-01-01_0001
```

### Run capture

- `reports/day3/runs/day3_quarantine_*`

---

## 6. Day 3.4 — Retry does not duplicate

### What we did

End-to-end retry proof on the live Render warehouse:

1. Snapshot counts  
2. Bronze `--all` twice  
3. Silver `--all` twice  
4. Snapshot again — must match baseline  

### Results

| Layer | Retry 1 | Retry 2 |
|---|---|---|
| Bronze | 5 skipped | 5 skipped |
| Silver | 5 skipped | 5 skipped |

Baseline = final: Bronze 3,000 / 2,000 · Silver 3,000 / 2,000 · quarantine 0. Each `batch_id` still exactly 1,000 rows.

### Run capture

- `reports/day3/runs/day3_retry_idempotency_*`

---

## 7. Day 3 done criteria

| Criterion | Status | How we know |
|---|---|---|
| Idempotent Bronze per batch | Met | Ledger skip; 3.1 + 3.4 captures |
| Silver typing / standardization | Met | Typed timestamps/numerics; slice KPIs |
| Invalid rows quarantined with reason | Met | Inject demo 995+5; reason codes stored |
| Good rows land once; counts reconcile | Met | accepted + quarantined = bronze row_count |
| Retry does not duplicate | Met | Baseline == final after `--all`×2 each layer |

---

## 8. End-to-end mental model (after Day 3)

```text
data/batches/incoming/clean/
        │
        ▼
bronze.order_events / shipping_outcomes     # 3.1 text + batch_id
bronze.ingest_batches                       # idempotent ledger
        │
        ▼
silver.order_events / shipping_outcomes     # 3.2 typed + 3.3 valid only
silver.quarantine                           # 3.3 invalid + reasons
silver.publish_batches                      # publish ledger
        │
        ▼
Day 4 Gold KPIs / dims-facts
```

---

## 9. Artifact index

### Scripts / DDL

| Path | Role |
|---|---|
| `pipelines/ingestion/002_bronze_batch.sql` | 3.1 Bronze batch tables |
| `pipelines/ingestion/ingest_bronze_batch.py` | 3.1 loader |
| `pipelines/ingestion/run_ingest_bronze_batch.sh` | 3.1 runner |
| `pipelines/silver/001_silver_typed.sql` | 3.2 typed tables |
| `pipelines/silver/002_silver_quarantine.sql` | 3.3 quarantine |
| `pipelines/silver/validate_rules.py` | 3.3 rules |
| `pipelines/silver/build_silver.py` | 3.2–3.3 builder |
| `pipelines/silver/run_build_silver.sh` | Silver runner |

### Reports

| Path | Role |
|---|---|
| `reports/day3/Day3_Build_Report.md` | This document |
| `reports/build_progress.html` | Tabbed Day 1–4 progress |
| `reports/day3/runs/day3_bronze_batch_ingest_*` | 3.1 |
| `reports/day3/runs/day3_silver_typing_*` | 3.2 |
| `reports/day3/runs/day3_quarantine_*` | 3.3 |
| `reports/day3/runs/day3_retry_idempotency_*` | 3.4 |

---

## 10. Explicitly out of Day 3 (next)

- Gold dim/fact + KPI refresh → **Day 4** (done — see `day4/Day4_Build_Report.md` / build progress Day 4 tab)
- Scheduled DAG / timer → **Day 5**
- FastAPI / UI → **Days 6–7**
- Runtime anomaly detector on spiked profile → **Day 8**
