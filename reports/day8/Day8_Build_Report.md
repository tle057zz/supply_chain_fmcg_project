# Day 8 — Risk, anomaly, and Data Operations (detailed report)

**Status:** Complete  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 8  
**Done when:** Injected delay batch creates a visible alert.

The screens read published Gold and the local replay files. They do not recompute the late rate, and they do not release a batch.

---

## 1. Goal

Score open orders, alert when a shipping-outcome batch jumps, and show pipeline state on Data Operations.

```text
/           Executive Overview     stored late-shipping alerts
/orders     Order & Logistics      baseline risk for open orders
/operations Data Operations        replay, batches, runs, quarantine
```

Contract: [`docs/Day6_API.md`](../../docs/Day6_API.md).

---

## 2. What we achieved

| Plan item | Met? | Result |
|---|---|---|
| Baseline late-shipping risk on eligible open orders | Yes | Score is the market × mode late rate when that slice has at least 30 outcomes; otherwise the shipping-mode rate. High risk is a score above the snapshot late rate |
| Business anomaly detection on the demo spike batch | Yes | Sequence 12, `transactions_shipping_outcome_2015-02-02_0006`, stored two high alerts. Both are on Executive Overview |
| Data Operations: runs, accepted/rejected, quarantine, replay | Yes | `/operations` shows the four sections. Release stays on the scheduler |

The Day 8 build on 18 December 2026 published scores and the detector against the clean snapshot then in the warehouse (`2026-12-18T10:19:21.289622Z`, 1,347 orders, 3,000 outcomes). That snapshot had no alert, which matched the clean batches: the largest jump versus earlier outcome batches was 12.04 points on Standard Class and 9.78 points overall. The detector proof used a rolled-back all-late batch. The spiked file was not loaded then, because the clean replay still expected the clean checksum for the same `batch_id`.

The visible alert was confirmed when the demo profile published sequence 12 on 19 December 2026. The 22 December check below is that same snapshot.

---

## 3. How to run

Score open orders:

```bash
python3 pipelines/gold/score_delivery_risk.py
python3 pipelines/gold/score_delivery_risk.py --check
```

Detect a late-rate jump:

```bash
python3 pipelines/gold/detect_delay_anomaly.py
python3 pipelines/gold/detect_delay_anomaly.py --check
```

`run_once` scores risk with the Gold build and runs the detector after reconcile. API and app:

```bash
SUPPLYCHAIN_API_TOKEN=demo-token python3 -m uvicorn backend.app.main:app --port 8001
cd frontend && npm run dev -- --port 3001
```

Open `http://localhost:3001`. The demo token stays in gitignored `frontend/.env.local`.

---

## 4. Late-shipping risk

Eligible order: a row in `gold.fact_orders` with no shipping outcome and a status other than `CANCELED`. The score does not read that order's shipping days, delivery status, or late label.

| Rule | Value |
|---|---|
| Model | `shipping_mode_late_rate_v1` |
| Baseline | Market × mode when that slice has at least 30 outcomes; otherwise the shipping mode |
| High risk | `risk_score` greater than `gold.current_snapshot.late_shipping_rate` |
| Tables | `gold.delivery_risk_publish`, `gold.feature_delivery_risk` |
| API | `GET /api/v1/predictions/delivery-risk` |

Order & Logistics lists the highest scores and applies the same market, mode, status, and date filters as the order list. An order that already has a shipping outcome shows that risk scores cover orders still waiting. A canceled order is left out.

On the 18 December clean snapshot the checked call scored **322** open orders, **124** above the snapshot late rate of **0.51533333**. The top row was order **1430**, LATAM First Class, score **0.96437659**, baseline 379 of 393. Order 1, which already had an outcome, returned an empty list.

Gold build publishes the same scores for the current snapshot. Publishing again for that snapshot replaces the rows and leaves `snapshot_at` unchanged.

---

## 5. Late-rate alerts

The detector reads published `gold.fact_shipping_outcomes` only. It compares the latest `source_batch_id` with every earlier outcome batch, for the overall rate and for Standard Class. Both sides need at least 100 outcomes. An alert is stored when the latest rate is more than 15 percentage points above that baseline (`observed_minus_baseline_gt_0_15`). Valid late rows stay in Gold.

| Rule | Value |
|---|---|
| Minimum sample | 100 outcomes on each side |
| Threshold | more than 0.15 |
| Severity | `high` |
| Uniqueness | one row per metric, scope, and batch |
| Table | `gold.business_alerts` |
| API | `GET /api/v1/alerts` |

The 15-point gap sits above the clean replay's largest jump and below the delay-spike batch versus earlier outcome batches: 15.54 points overall and 20.91 points on Standard Class. The detector does not read `ground_truth/` or the flip list.

`gold.business_alerts` is not truncated on a Gold rebuild. Detecting the same metric, scope, and batch again does not insert a second row. A later snapshot keeps the stored alert. Executive Overview lists stored alerts above the filters. Market and mode filters do not hide them.

Unit checks: `python3 -m unittest tests.test_delay_anomaly`. A sample under 100 does not alert. An exact 0.15 gap does not alert. Clean batch 0003 on Standard Class stays under the threshold. Spiked 0006 versus clean 0001–0005 clears both scopes.

---

## 6. Data Operations

`/operations` is read-only. The page says the scheduler releases the next batch. There is no release button and no replay POST.

| Section | Source |
|---|---|
| Replay | `GET /api/v1/pipelines/replay` — local `checkpoint.json` and the next step in `release_schedule.json` |
| Accepted and quarantined | `GET /api/v1/pipelines/batches` — `silver.publish_batches` joined to `bronze.ingest_batches` |
| Pipeline runs | `GET /api/v1/pipelines/runs` — `run_history.jsonl` |
| Quarantine | `GET /api/v1/data-quality/violations` — `silver.quarantine`. The row payload is not returned |

The default events directory is `data/batches/events/anomaly_delay_spike`. `SUPPLYCHAIN_EVENTS_DIR` selects another profile. The replay response omits filesystem paths. Page size is 20. Quarantined count is the rejected count.

On 18 December the first Data Operations check used the clean profile: 7 batches, 7,000 received, 7,000 accepted, 0 quarantined, last release sequence 7, next sequence 8. Replay unit checks: `python3 -m unittest tests.test_replay_status`.

---

## 7. Live snapshot check

Checked at 2026-12-22 08:40 UTC against the live Render warehouse and the local app. Header time: **Updated Dec 19, 2026, 6:01:55 AM UTC**. Run **11**.

| | Value |
|---|---|
| snapshot_at | `2026-12-19T06:01:55.752816Z` |
| orders / units | 2,012 / 13,291 |
| revenue / profit | 1,062,259.99 / 129,886.07 |
| outcomes / late | 6,000 / 3,315 |
| late rate | 0.5525 (55.3%) |

### Risk

Order & Logistics showed **39 open orders. 8 above the snapshot late rate of 55.3%.** The list is the highest 10 of 39. Top API row: order **2265**, LATAM Second Class, score **0.77581864**, baseline 924 of 1,191.

### Alerts

Executive Overview showed **2 stored**:

| Alert | Scope | Observed | Baseline |
|---|---|---|---|
| 16 | Standard Class | 56.9% (344 of 605) | 35.9% (1,092 of 3,038) |
| 15 | Overall | 68.2% (682 of 1,000) | 52.7% (2,633 of 5,000) |

Both rows name batch `transactions_shipping_outcome_2015-02-02_0006`. The page notes that a stored alert stays after later batches, and that those late rows stay in the published totals.

### Data Operations

| Check | Result |
|---|---|
| Replay | Last release sequence 12, `transactions_shipping_outcome_2015-02-02_0006`. Next is sequence 13, `transactions_order_2015-02-05_0007` |
| Batches | 12 batches, 12,000 received, 12,000 accepted, 0 quarantined |
| Runs | 1–5 of 5. Sequence 12 stages include `anomaly ok` |
| Quarantine | No quarantined rows |

Capture: `reports/day8/runs/day8_snapshot_check.json`. The Day 10 proof recorded the same two alerts when sequence 12 was first published (`reports/day10/runs/day10_baseline.json`).

---

## 8. Artifacts

| Kind | Path |
|---|---|
| Markdown report | `reports/day8/Day8_Build_Report.md` |
| Snapshot capture | `reports/day8/runs/day8_snapshot_check.json` |
| Risk publish | `pipelines/gold/004_gold_delivery_risk.sql`, `pipelines/gold/score_delivery_risk.py` |
| Alert publish | `pipelines/gold/005_gold_business_alerts.sql`, `pipelines/gold/detect_delay_anomaly.py` |
| API | `backend/app/risk.py`, `backend/app/alerts.py`, `backend/app/batches.py`, `backend/app/replay.py` |
| Screens | `frontend/src/components/risk-scores.tsx`, `business-alerts.tsx`, `operations-panel.tsx` |
| Checks | `tests/test_delay_anomaly.py`, `tests/test_replay_status.py` |

---

## 9. Day 8 complete — next

- Incident report, recommendation, approve/reject/assign, and the copilot → **Day 9**
- Scripted demo path through the delay spike → **Day 10**
