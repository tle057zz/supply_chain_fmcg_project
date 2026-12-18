# Day 6 — Backend API (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 6 tab).

**Status:** Complete (6.1–6.8)  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 6  
**Done when:** UI can be built against stable endpoints.

Contract: [`docs/Day6_API.md`](../../docs/Day6_API.md).

---

## 1. Goal

Serve the warehouse Day 5 already publishes. The API reads Gold, quarantine, and run history. It does not recompute KPI totals from fact tables, and it does not copy Gold into a second serving schema. `gold.current_snapshot` and the fact tables are the serving data.

```text
GET /health                         open
GET /api/v1/kpis                    bearer → gold.current_snapshot + kpi_by_market_mode
GET /api/v1/orders                  bearer → gold.fact_orders
GET /api/v1/orders/{order_id}       bearer → order + items + outcomes
GET /api/v1/pipelines/runs          bearer → run_history.jsonl
GET /api/v1/data-quality/violations bearer → silver.quarantine
```

Warehouse: the same Render Postgres as Bronze, Silver, and Gold (`pipelines/ingestion/.db_env`).

---

## 2. Task status overview

| Task | Title | Status | Primary artifacts |
|---|---|---|---|
| 6.1 | FastAPI shell + Render connection | Done | `backend/app/main.py`, `backend/app/db.py` |
| 6.2 | Demo auth stub | Done | `backend/app/auth.py` |
| 6.3 | Health | Done | `backend/app/routers/health.py` |
| 6.4 | KPIs | Done | `backend/app/kpis.py`, `backend/app/routers/kpis.py` |
| 6.5 | Orders | Done | `backend/app/orders.py`, `backend/app/routers/orders.py` |
| 6.6 | Pipeline runs | Done | `backend/app/runs.py`, `backend/app/routers/pipelines.py` |
| 6.7 | Quality violations | Done | `backend/app/quality.py`, `backend/app/routers/quality.py` |
| 6.8 | Contract + snapshot proof | Done | `docs/Day6_API.md` |

Start from the repo root:

```bash
python3 -m pip install -r backend/requirements.txt
SUPPLYCHAIN_API_TOKEN=demo-token python3 -m uvicorn backend.app.main:app --port 8001
```

`/api/v1/*` requires `Authorization: Bearer` matching `SUPPLYCHAIN_API_TOKEN`. `/` and `/health` stay open. A missing or wrong token returns **401**. If the token is unset, `/api/v1` returns **503**.

---

## 3. Day 6.1 — Shell

### What we did

- Package `backend/` with FastAPI, Uvicorn, and Pydantic. `psycopg2` is the existing warehouse driver.
- Connection reads `External Database URL` from `pipelines/ingestion/.db_env` and sets `sslmode=require` unless the URL already sets `sslmode`.
- `python3 -m backend.app.db` prints the host and database name, then runs `SELECT 1`. It does not print the URL.

### Check

```text
Connecting to dpg-dcd042dbedkc7396laf0-a.oregon-postgres.render.com/supplychain_8gwm
database ok
```

`GET /` returned `{"service":"supplychainiq","status":"shell"}`.

---

## 4. Day 6.2 — Auth stub

One shared demo token. This is not a user login.

| Call | Result |
|---|---|
| `GET /api/v1/session` with no token | **401** |
| `Bearer wrong` | **401** |
| `Bearer demo-token` | **200** `{"authenticated":true}` |

`GET /api/v1/session` is only the probe. Later `/api/v1` routes use the same dependency.

---

## 5. Day 6.3 — Health

`GET /health` connects to Postgres and reads `gold.current_snapshot`. No bearer token.

| State | HTTP | Body |
|---|---|---|
| Snapshot row exists | 200 | `status=ok`, `database=ok`, `snapshot_at` |
| View empty | 200 | `status=not_published`, no KPI numbers |
| Postgres unreachable | 503 | `status=unavailable` |

Checked response:

```json
{"status":"ok","database":"ok","snapshot_at":"2026-12-16T13:55:37.615022Z"}
```

---

## 6. Day 6.4 — KPIs

`GET /api/v1/kpis` reads published Gold only.

- Unfiltered `totals` come from `gold.current_snapshot`: orders, units, revenue, profit, outcome count, late count, late rate, plus `snapshot_at`, `run_id`, and `silver_fingerprint`.
- Slices come from `gold.kpi_by_market_mode` for that same `snapshot_at`.
- Query `market` and `shipping_mode` narrow the slices. Filtered totals are the sums of those slices. `snapshot_at` stays the published timestamp.
- Empty Gold returns **404**.

Money and rates are JSON strings so the published decimals stay exact.

### Checked unfiltered totals (run 4)

| Field | Value |
|---|---|
| snapshot_at | `2026-12-16T13:55:37.615022Z` |
| orders | 1,019 |
| units | 6,668 |
| revenue | 532,993.52 |
| profit | 63,179.56 |
| outcome_count | 3,000 |
| late_count | 1,546 |
| late_shipping_rate | 0.51533333 |
| slices | 8 (`LATAM` and `UNKNOWN` × 4 shipping modes) |

`?market=LATAM` kept the same `snapshot_at` and returned 4 LATAM slices. Order, unit, revenue, and profit totals stayed the same because every order is LATAM. Outcomes dropped to **2,883** / late **1,493** (rate **0.51786334**). The other **117** outcomes are `UNKNOWN`: shipping rows whose order has not arrived yet.

A call with no token returned **401**.

---

## 7. Day 6.5 — Orders

`GET /api/v1/orders` reads `gold.fact_orders`.

- Filters: `market`, `shipping_mode`, `order_status`, `date_from`, `date_to`.
- Pagination: `limit` default 50, maximum 100; `offset` default 0.
- The page carries `snapshot_at` from `gold.current_snapshot` and `total`.

`GET /api/v1/orders/{order_id}` returns that order, `gold.fact_order_items`, and `gold.fact_shipping_outcomes`. An order with no outcome yet is valid and returns `outcomes: []`. An unknown id returns **404**.

### Check

| Call | Result |
|---|---|
| No token | **401** |
| `limit=2` | **200**, total **1,019**, same snapshot as `/health` |
| First row | order **1**, `CLOSED`, Standard Class, LATAM, 2015-01-01 |
| `GET /api/v1/orders/1` | 1 item and 1 outcome |
| `GET /api/v1/orders/1050` | 2 items and `outcomes: []` |
| `GET /api/v1/orders/999999999` | **404** |
| `limit=101` or a bad date | **422** |

---

## 8. Day 6.6 — Pipeline runs

`GET /api/v1/pipelines/runs` reads `data/batches/events/clean/run_history.jsonl`. `SUPPLYCHAIN_EVENTS_DIR` points the route at another events directory. The path is not a query parameter.

Newest run first. Each record keeps `status`, `batch_id`, `release_seq`, `recovered`, `stages`, `accepted_count`, `quarantined_count`, `snapshot_at`, `watermark`, and `error`. A missing file returns an empty list. A broken JSON line returns **500**.

### Check

| Call | Result |
|---|---|
| No token | **401** |
| Demo token, default file | **200** `{"total":0,"limit":50,"offset":0,"runs":[]}` |

The live history file is not on disk, so the empty list is the current warehouse-side state. A temporary three-run file confirmed newest-first order and `offset`.

---

## 9. Day 6.7 — Quality violations

`GET /api/v1/data-quality/violations` reads `silver.quarantine`.

- Filters: `batch_id`, `event_type`, `reason_code` (`reason_code = ANY(reason_codes)`).
- Fields: `quarantine_id`, `batch_id`, `event_type`, `reason_codes`, `order_item_id_raw`, `order_id_raw`, `quarantined_at`.
- The row `payload` is not returned.
- Same `limit` / `offset` cap as orders.

### Check

| Call | Result |
|---|---|
| No token | **401** |
| Demo token | **200**, `total` **0** |
| `reason_code=negative_quantity` | **200**, `total` **0** |

`silver.quarantine` has no rows. The Day 3 inject demo was restored, so an empty list is the current table, not a failed route.

---

## 10. Day 6.8 — Contract and snapshot proof

`docs/Day6_API.md` lists every route, the auth rule, query parameters, and one example response each.

Two KPI calls and `GET /health` returned the same `snapshot_at`. Unfiltered KPI totals matched `SELECT` from `gold.current_snapshot` for run 4:

| Field | Warehouse | API |
|---|---|---|
| snapshot_at | `2026-12-16T13:55:37.615022Z` | same |
| orders | 1019 | 1019 |
| units | 6668 | 6668 |
| revenue | 532993.52 | 532993.52 |
| profit | 63179.56 | 63179.56 |
| outcome_count | 3000 | 3000 |
| late_count | 1546 | 1546 |
| late_shipping_rate | 0.51533333 | 0.51533333 |

Capture: `reports/day6/runs/day6_snapshot_check.json`.

After the next `python3 -m orchestration.run_once` or `./pipelines/gold/run_build_gold.sh`, the following KPI call must show the new `snapshot_at`. Day 7 ran that check: `reports/day7/runs/day7_snapshot_refresh.json`.

---

## 11. Acceptance vs plan

| Plan item | Met? |
|---|---|
| FastAPI health, KPIs, orders, pipeline runs, quality violations | Yes (6.3–6.7) |
| Filters, pagination, snapshot timestamp | Yes |
| Auth stub good enough for a demo | Yes (6.2) |
| Serve published Gold | Yes. Read in place; no second serving copy |
| UI can be built against stable endpoints | Yes. Contract in `docs/Day6_API.md` |

---

## 12. Day 6 complete — next

- Web app P1 screens (Executive Overview, Order & Logistics) → **Day 7** (complete — see `reports/day7/Day7_Build_Report.md`)
