# Day 9 — AI Decision Center (detailed report)

**Status:** Complete  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 9  
**Done when:** A manager can approve or reject a recommendation with an audit trail.

The Decision Center reads stored alerts, recommendations, and decisions. It does not recompute the late rate, and a decision does not change shipping, orders, or prices.

---

## 1. Goal

Turn a stored late-shipping alert into a review a person can approve, reject, or assign, and answer a question only from published tools.

```text
alert row
  → incident report (template, copied rates)
  → one recommendation (pending_review)
  → approve or reject, then assign after approval
  → copilot answer checked against the tool result
```

Contract: [`docs/Day6_API.md`](../../docs/Day6_API.md).

---

## 2. What we achieved

| Plan item | Met? | Result |
|---|---|---|
| Incident report from verified anomaly evidence | Yes | `GET /api/v1/alerts/{alert_id}` copies one `gold.business_alerts` row. Backlog and capacity are labeled hypotheses |
| Recommendation with assumptions | Yes | One `gold.ai_recommendations` row per alert. A second publish does not insert another row or overwrite a decision |
| Approve, reject, and assign with an audit trail | Yes | Pending rows can be approved or rejected. A task is created only after approval. Each transition is appended to `gold.decision_history` |
| Read-only copilot over trusted tools | Yes | `POST /api/v1/copilot/query` calls one of five tools. The question is not sent to SQL |
| Validate answer numbers against those tools | Yes | Every number in the answer must match the tool payload. A mismatch is withheld |

There is no language model in this step. The incident, the recommendation, and the copilot answer are templates. `model_version` on the copilot response is `template`.

---

## 3. How to run

Publish a recommendation for each current-snapshot alert:

```bash
python3 pipelines/gold/publish_recommendations.py
python3 pipelines/gold/publish_recommendations.py --check
```

`run_once` runs that publish after the anomaly stage.

Decision proof, including a rolled-back approve, reject, and assign:

```bash
python3 -m backend.app.decisions --check
python3 -m unittest tests.test_incident_report tests.test_recommendations tests.test_decisions tests.test_copilot
```

API and app:

```bash
SUPPLYCHAIN_API_TOKEN=demo-token python3 -m uvicorn backend.app.main:app --port 8001
cd frontend && npm run dev -- --port 3001
```

Open `http://localhost:3001/decisions`. The demo token stays in gitignored `frontend/.env.local`.

---

## 4. Incident report

`backend/app/incidents.py` loads one alert that belongs to `gold.current_snapshot`. The report copies `metric`, `scope`, `baseline_rate`, `observed_rate`, both outcome counts, `batch_id`, `threshold_rule`, and that row's snapshot. It does not divide late counts by outcome counts.

| Field | Rule |
|---|---|
| `report_kind` | `template` |
| Hypotheses | Fulfilment backlog, Capacity constraint. Both labels are `hypothesis` |
| Assumptions | Rates are copied. Counts are shipping-outcome rows, not confirmed distinct shipments. Hypotheses are not findings |
| Missing alert | **404** |

---

## 5. Recommendation

`pipelines/gold/publish_recommendations.py` inserts one row per stored alert. The unique keys are `alert_id` and `(snapshot_at, scope)`. `INSERT … ON CONFLICT DO NOTHING` leaves a later decision and `created_at` in place.

| Field | Rule |
|---|---|
| Status on insert | `pending_review` |
| `requires_human_approval` | true, and the check stays true |
| Evidence | The incident evidence plus grain `shipping_outcome` |
| Actions | Review the affected batch. Request fulfilment capacity for the scope |
| Writes | `gold.ai_recommendations` only. Fact tables are not updated |

`GET /api/v1/recommendations` returns the current snapshot. An empty snapshot returns `total: 0`.

---

## 6. Decisions

`POST /api/v1/recommendations/{id}/decision` approves or rejects a pending row. The body needs a reviewer and a rationale. `POST /api/v1/tasks` assigns one follow-up only when the status is `approved`, then sets the status to `assigned`.

| Case | Result |
|---|---|
| Approve or reject while pending | **200**. One `gold.decision_history` row copies the stored evidence |
| Blank reviewer or rationale | **422** |
| Decision when the status is not pending | **409** |
| Assign before approval, after rejection, or when a task already exists | **409** |
| Unknown id on the current snapshot | **404** |
| Later publish of the same alert | The status and history stay |

The history row is written by selecting `evidence` from `gold.ai_recommendations`. It does not recompute the late rate. A decision does not change `gold.fact_shipping_outcomes`, `gold.fact_orders`, or `gold.fact_order_items`.

---

## 7. Decision Center

`/decisions` replaced the nav placeholder. Each card shows the summary, evidence, hypotheses, recommended actions, assumptions, and audit history.

| Status | What the card offers |
|---|---|
| `pending_review` | Approve and reject forms |
| `approved` | Assign form: owner, due date, reviewer, rationale |
| `rejected` | The card states that a rejected recommendation cannot be assigned |
| `assigned` | The open task, plus both audit rows |

A blank reviewer or rationale stays on the page with the message that both are required. The queue for a snapshot with no alert says that a recommendation is saved when a late-shipping alert is stored.

---

## 8. Copilot

`POST /api/v1/copilot/query` selects one tool. The question is not interpolated into SQL. Forecasts, scenario math, and period comparison return `unsupported` and no figures.

| Tool | Reads |
|---|---|
| `get_business_kpis` | `gold.current_snapshot`, or `gold.kpi_by_market_mode` when a market or mode filter is set |
| `analyze_shipping_mode` | The same KPI read, one slice or the published mode breakdown |
| `get_high_risk_orders` | `gold.delivery_risk_publish` and `gold.feature_delivery_risk`, at most 5 returned orders |
| `investigate_anomaly` | `gold.business_alerts` for the current snapshot |
| `get_recommendations` | `gold.ai_recommendations` for the current snapshot |

`validation.status` is `matched` only when every number in the answer equals the tool value at the cited path, scope, and grain. A draft that contains another number is withheld. The returned text is then an evidence-only list of the tool values, or no figures if that list cannot be checked. `model_version` is `template`. `prompt_version` is `copilot_template_v1`.

The same page asks from this route. The answer lists the tool, the checked count, the hypotheses, and each cited value.

---

## 9. 22 December check

Read against the live warehouse. The published snapshot is the Day 10 spike snapshot, `2026-12-19T06:01:55.752816Z`, run 11. This check did not approve or reject again.

| KPI | Value |
|---|---:|
| Orders | 2,012 |
| Units | 13,291 |
| Revenue | 1,062,259.99 |
| Profit | 129,886.07 |
| Outcomes / late | 6,000 / 3,315 |
| Late rate | 0.5525 |

### Incident reports

Both reports are `template`. The rates below are the stored alert rates. Dividing the overall late count by its outcome count is 0.682, which matches the stored rate. The Standard Class stored rate is 0.56859504. The report text says those rates are copied and are not recalculated.

| Alert | Scope | Observed | Baseline | Batch |
|---|---|---|---|---|
| 16 | Standard Class | 0.56859504 (344 of 605) | 0.359447 (1,092 of 3,038) | `transactions_shipping_outcome_2015-02-02_0006` |
| 15 | Overall | 0.682 (682 of 1,000) | 0.5266 (2,633 of 5,000) | same batch |

Both reports label Fulfilment backlog and Capacity constraint as hypotheses.

### Stored decisions

| Recommendation | Alert | Status | Audit |
|---|---|---|---|
| 23 | 15, overall | `approved` | decision 10, demo-reviewer, pending review → approved, 2026-12-19T06:07:23Z. Rationale: “Approve the overall late-shipping review for the spike batch.” |
| 24 | 16, Standard Class | `rejected` | decision 11, Lee, pending review → rejected, 2026-12-19T07:15:33Z. Rationale: “No clue.” |

Both history rows copy the recommendation evidence, including the rates above. Neither recommendation has a task. `requires_human_approval` is still true.

### Copilot

| Question | Result |
|---|---|
| Published orders, revenue, profit, and late shipping rate | `answered`, `get_business_kpis`, 7 numbers matched. The answer is 2,012 orders, 13,291 units, revenue 1062259.99, profit 129886.07, late rate 0.5525 from 3,315 of 6,000. Those seven values equal `GET /api/v1/kpis` |
| Why did late shipping increase? | `answered`, `investigate_anomaly`, 14 numbers matched. The answer says the records do not establish a cause, labels both hypotheses, and copies both alert rates and counts |
| What if we lower the late rate? | `unsupported`. No tool, no figures |

Capture: `reports/day9/runs/day9_snapshot_check.json`.

### Unit tests

```bash
python3 -m unittest tests.test_incident_report tests.test_recommendations tests.test_decisions tests.test_copilot
```

24 tests, OK, on 22 December 2026. The tests cover copied rates, a withheld mismatched number, the decision status rules, and the absence of SQL in the copilot module.

---

## 10. Artifacts

| Kind | Path |
|---|---|
| Markdown report | `reports/day9/Day9_Build_Report.md` |
| Snapshot capture | `reports/day9/runs/day9_snapshot_check.json` |
| Incident report | `backend/app/incidents.py` |
| Recommendations | `pipelines/gold/006_gold_recommendations.sql`, `pipelines/gold/publish_recommendations.py` |
| Decisions | `pipelines/gold/007_gold_decisions.sql`, `backend/app/decisions.py` |
| Copilot | `backend/app/copilot.py`, `backend/app/routers/copilot.py` |
| Screen | `frontend/src/app/decisions/page.tsx`, `frontend/src/components/decision-center.tsx`, `frontend/src/components/copilot-panel.tsx` |
| Checks | `tests/test_incident_report.py`, `tests/test_recommendations.py`, `tests/test_decisions.py`, `tests/test_copilot.py` |

---

## 11. Day 9 complete — next

The manager can read the stored evidence and approve or reject it. The audit row keeps the reviewer, the rationale, and the rates that were stored on the recommendation.

Scripted demo through the delay spike, one-command startup, and the quarantine beat → **Day 10**.
