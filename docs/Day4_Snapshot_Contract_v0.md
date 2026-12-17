# Day 4 — Gold snapshot contract v0

Version: **v0** · Scope: UI / API data freshness for published Gold KPIs  
Aligns with `SupplyChainIQ_Project_Plan.md` (freshness indicator; coherent snapshots) and KPI catalog open decision #4.

---

## Purpose

Every Gold KPI response the UI (or Day 6 API) shows must carry a **single** `snapshot_at` so users know which warehouse publish they are looking at. Do not mix rows from different publishes.

---

## Canonical read

```sql
SELECT * FROM gold.current_snapshot;
```

| Field | Meaning |
|---|---|
| `snapshot_at` | UTC timestamp of the Gold publish the KPIs belong to (UI freshness) |
| `built_at` | When the ledger row was written (may equal `snapshot_at` on full rebuild) |
| `silver_fingerprint` | Hash of `silver.publish_batches` that produced this Gold |
| `run_id` | `gold.publish_runs` identity |
| `orders` / `units` / `revenue` / `profit` / `late_*` | Catalog KPI totals for this snapshot |
| `market_mode_slices` | Row count in `gold.kpi_by_market_mode` for the same `snapshot_at` |

Empty view ⇒ Gold not published yet (`./pipelines/gold/run_build_gold.sh`).

---

## Coherence rules

1. `gold.publish_runs.snapshot_at` for the current fingerprint **equals** `gold.kpi_totals.snapshot_at`.
2. Every `gold.kpi_by_market_mode.snapshot_at` **equals** that same value (one distinct timestamp).
3. `gold.current_snapshot` joins on both `silver_fingerprint` and `snapshot_at` so stale KPI rows cannot attach to a newer ledger row.
4. Rebuild (`--replace`) refreshes dims/facts/KPIs under one new `snapshot_at`.

Verify with:

```bash
./pipelines/gold/run_reconcile_gold.sh --scope freshness
```

---

## API / UI guidance (Day 6+)

- Include `snapshot_at` on every KPI payload (totals and market×mode).
- Display as “Data as of …” (local timezone OK; store UTC).
- After a scheduled Gold refresh, clients should re-fetch; if `snapshot_at` unchanged, UI may keep showing the same numbers.
- Do not compute KPIs in the request path — read published Gold only.

---

## Out of scope (later)

- Multi-version history browsing in the UI
- Per-table watermarks beyond Gold publish
- Streaming / sub-second freshness
