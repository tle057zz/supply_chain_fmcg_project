# Day 7 — Web app P1 screens (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 7 tab).

**Status:** Complete  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 7  
**Done when:** the app reflects the live Gold snapshot after a batch run.

The screens read the Day 6 API. They do not recompute orders, units, revenue, profit, or late rate. Average order value is the only figure derived in the page (`revenue / orders`).

---

## 1. Goal

Show the published warehouse on two P1 screens, with one freshness time in the header.

```text
/          Executive Overview     KPI cards, market × mode charts, filters
/orders    Order & Logistics      filterable order list, late-rate chart, order detail
```

Data Operations and Decision Center stay labeled **Later**. They are not links. Day 7 also left late-shipping **scores** as a static note. Scoring is Day 8.

---

## 2. What we achieved

| Plan item | Met? | Result |
|---|---|---|
| Shared layout and nav | Yes | Header shows `gold.current_snapshot.snapshot_at`. Nav: Executive Overview, Order & Logistics |
| Executive Overview | Yes | Orders, units, revenue, profit, late rate, average order value, three charts, market and mode filters |
| Order & Logistics | Yes | List, filters, paging, late-rate chart, line items, scheduled vs real days, observed late flag |
| App follows a new Gold snapshot | Yes | One `run_once` moved the header time and the KPI cards together |

The demo token stays on the server (`frontend/.env.local`). It is not a `NEXT_PUBLIC_` variable, and the API has no browser CORS middleware.

---

## 3. How to run

API, from the repo root:

```bash
SUPPLYCHAIN_API_TOKEN=demo-token python3 -m uvicorn backend.app.main:app --port 8001
```

App:

```bash
cd frontend && npm run dev -- --port 3001
```

`frontend/.env.local` (gitignored):

```text
SUPPLYCHAIN_API_URL=http://127.0.0.1:8001
SUPPLYCHAIN_API_TOKEN=demo-token
```

Open `http://localhost:3001`. Port 3001 is used because 3000 was already taken. Stack: Next.js 16, React 19, TypeScript, Tailwind 4, Recharts.

---

## 4. Shared shell

- `frontend/src/app/layout.tsx` wraps every page with the header and nav.
- `GET /health` supplies the header time. The checked label was **Updated Dec 18, 2026, 10:19:21 AM UTC**.
- Missing snapshot: “Snapshot not published.” Warehouse down: “Warehouse unavailable.”
- Money is USD with 2 decimals. Rates are percents with 1 decimal, from the API’s ratio string.

---

## 5. Executive Overview

`frontend/src/app/page.tsx` loads `GET /api/v1/kpis`.

| Card | Source |
|---|---|
| Orders, units, revenue, profit | Published totals |
| Late shipping rate | Published rate, caption `late_count of outcome_count outcomes` |
| Average order value | `revenue / orders` in the page. Shown as — when orders are 0 |

Filters are market and shipping mode. The option lists come from an unfiltered KPI call, because a filtered call returns only the matching slices. Filtered totals are the API’s slice sums. `snapshot_at` stays the published time.

Charts: late shipping rate, revenue, and profit, grouped by shipping mode with one series per market.

Unpublished Gold shows “Gold snapshot is not published.” (HTTP 404). A down warehouse shows “Warehouse is unavailable.” (HTTP 503).

---

## 6. Order & Logistics

`frontend/src/app/orders/page.tsx` loads `GET /api/v1/orders`. Page size is 50. Previous and Next keep the current filters. Apply resets the page to the first 50.

| Filter | Effect |
|---|---|
| Market, shipping mode | Order list and the late-rate chart |
| Status, date from, date to | Order list only |

The late-rate chart is the same published slices as Executive Overview. The caption says status and dates filter the list.

`/orders/{orderId}` loads `GET /api/v1/orders/{order_id}`: line items, then each shipping outcome with scheduled days, real days, delivery status, and observed late (Late / On time). `outcomes: []` shows “No shipping outcome is in this snapshot yet.” A missing id shows “Order not found.”

Checked on the run 4 snapshot, before the refresh in section 7:

| Check | Result |
|---|---|
| Unfiltered list | 1–50 of 1,019 |
| Status CLOSED | 1–50 of 112, then 51–100 and 101–112 |
| LATAM + CLOSED + 2015-01-01 to 2015-01-03 | 1–18 of 18. Chart stayed LATAM late rate, not a status-filtered rate |
| Date 2018-01-01 | “No orders match this filter.” Clear restored 1,019 |
| Order 1 | Standard Class, scheduled 4 days, real 2, “Advance shipping”, observed late On time |
| Order 1050 | 2 line items, no shipping outcome in that snapshot |
| `/orders/999999` and `/orders/not-a-number` | “Order not found.” |

On a 390px-wide viewport the order table scrolls sideways and the chart mode labels stay readable. Executive Overview still showed all three charts after the late-rate chart was shared with this page.

Day 7’s risk panel was the sentence “Late-shipping risk scores are not published yet.” It did not treat `late_delivery_risk` as a model score. That flag is the observed shipment result.

---

## 7. Live snapshot proof

Command:

```bash
python3 -m orchestration.run_once
```

Released **seq 7** `transactions_order_2015-01-18_0004` (1,000 order rows). Bronze loaded, Silver accepted 1,000 with 0 quarantined, Gold published **run 6**. Pipeline reconcile **PASS**. Freshness reconcile **PASS**. Both gates used the same `snapshot_at`.

A browser reload of Executive Overview and Order & Logistics then showed that new snapshot, not the previous one.

| | Before (run 4) | After (run 6) |
|---|---:|---:|
| snapshot_at | `2026-12-16T13:55:37.615022Z` | `2026-12-18T10:19:21.289622Z` |
| orders | 1,019 | 1,347 |
| units | 6,668 | 8,984 |
| revenue | 532,993.52 | 713,830.48 |
| profit | 63,179.56 | 83,036.28 |
| average order value | 523.06 | 529.94 |
| outcomes / late | 3,000 / 1,546 | 3,000 / 1,546 |
| late rate | 0.51533333 (51.5%) | 0.51533333 (51.5%) |
| market × mode slices | 8 | 4 |

The late rate stayed put because this batch was orders only. Shipping outcomes were still the previous 3,000. The order list changed with the cards: **1–50 of 1,347**, and the header on both pages was **Updated Dec 18, 2026, 10:19:21 AM UTC**. Overview showed **Run 6**.

Capture: `reports/day7/runs/day7_snapshot_refresh.json`.

---

## 8. Why the market list is LATAM

The dropdown is built from the published slices. It is not a fixed list of markets.

The source file has five markets (Day 1 profile): LATAM 51,594 · Europe 50,252 · Pacific Asia 41,260 · USCA 25,799 · Africa 11,614. The replay has released 7 of 362 batches, through 24 January 2015. That window is LATAM.

| Market | First orders | Replay step |
|---|---|---|
| Europe | 2015-05-31 | 51 |
| Pacific Asia | 2015-10-24 | 101 |
| USCA | 2016-04-01 | 157 |
| Africa | 2016-08-25 | about 205 |

Before this batch, 117 shipping rows were labeled `UNKNOWN`: the shipment was published and the order was not. Those orders arrived in seq 7, so the 117 rows joined LATAM. Example: LATAM First Class late count moved from 342/356 to 379/393, which is the old LATAM slice plus the 37 UNKNOWN First Class rows. The late total stayed 1,546.

Later markets appear in the filters and charts when their batches are released. The Day 10 demo does not require all 362 steps.

---

## 9. Artifacts

| Kind | Path |
|---|---|
| Markdown report | `reports/day7/Day7_Build_Report.md` |
| Refresh capture | `reports/day7/runs/day7_snapshot_refresh.json` |
| App | `frontend/` |
| API client | `frontend/src/lib/api.ts` |
| Overview | `frontend/src/app/page.tsx`, `frontend/src/components/overview-panel.tsx` |
| Orders | `frontend/src/app/orders/page.tsx`, `frontend/src/app/orders/[orderId]/page.tsx` |
| Shared shell | `frontend/src/components/app-header.tsx`, `frontend/src/components/app-nav.tsx` |

---

## 10. Day 7 complete — next

- Late-shipping risk scores, anomaly alerts, and the Data Operations page → **Day 8**
- Decision Center → **Day 9**
