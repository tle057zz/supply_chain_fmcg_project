# Day 4.4 — Snapshot timestamp for UI freshness

**Status:** Done (freshness gate PASS)  
**Contract:** `docs/Day4_Snapshot_Contract_v0.md`  
**View:** `gold.current_snapshot`

## What shipped

- DDL: `pipelines/gold/003_gold_snapshot.sql`
- Canonical read for UI/API: `SELECT * FROM gold.current_snapshot`
- Coherence checks: `./pipelines/gold/run_reconcile_gold.sh --scope freshness`
- Build prints: `UI freshness (gold.current_snapshot): snapshot_at=…`

## Current demo snapshot

| Field | Value |
|---|---|
| `snapshot_at` | 2026-12-16T07:22:40.397568+00:00 |
| `run_id` | 1 |
| `orders` | 1,019 |
| `market_mode_slices` | 4 |

`publish_runs`, `kpi_totals`, and all `kpi_by_market_mode` rows share that `snapshot_at`.

## Commands

```bash
./pipelines/gold/run_build_gold.sh
./pipelines/gold/run_reconcile_gold.sh --scope freshness
```
