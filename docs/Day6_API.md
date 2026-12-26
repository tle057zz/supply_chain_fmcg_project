# Day 6 — Backend API

Read-only FastAPI over the published warehouse. KPI numbers come from Gold. The API does not recompute them from fact tables.

Install and start from the repository root. One command starts the API and the web app (`docs/Day10_Local_Startup.md`):

```bash
python3 -m pip install -r backend/requirements.txt
./scripts/start_local.sh
```

The API alone is:

```bash
SUPPLYCHAIN_API_TOKEN=demo-token python3 -m uvicorn backend.app.main:app --port 8001
```

The token is the demo auth stub. Send it as `Authorization: Bearer <token>` on every `/api/v1` route. `GET /` and `GET /health` stay open. A missing or wrong token returns **401**. If `SUPPLYCHAIN_API_TOKEN` is unset, `/api/v1` returns **503**.

Money and rates are JSON strings so the published decimals stay exact. `limit` defaults to 50 and cannot exceed 100. `offset` defaults to 0.

## Routes

| Method | Path | Auth | Reads |
|---|---|---|---|
| GET | `/` | open | API shell |
| GET | `/health` | open | Postgres and `gold.current_snapshot` |
| GET | `/api/v1/session` | bearer | Token check only |
| GET | `/api/v1/kpis` | bearer | `gold.current_snapshot`, `gold.kpi_by_market_mode` |
| GET | `/api/v1/charts` | bearer | Published pandas chart grains for the current snapshot |
| GET | `/api/v1/orders` | bearer | `gold.fact_orders` |
| GET | `/api/v1/orders/{order_id}` | bearer | That order, its items, and its shipping outcomes |
| GET | `/api/v1/predictions/delivery-risk` | bearer | `gold.delivery_risk_publish`, `gold.feature_delivery_risk` |
| GET | `/api/v1/alerts` | bearer | Stored `gold.business_alerts` |
| GET | `/api/v1/alerts/{alert_id}` | bearer | That stored alert, plus `gold.current_snapshot` |
| GET | `/api/v1/recommendations` | bearer | Stored `gold.ai_recommendations` |
| GET | `/api/v1/recommendations/{id}` | bearer | That recommendation, `gold.decision_history`, and `gold.action_tasks` |
| POST | `/api/v1/recommendations/{id}/decision` | bearer | Updates that recommendation's status and appends `gold.decision_history` |
| POST | `/api/v1/tasks` | bearer | Assigns one task after approval and appends `gold.decision_history` |
| POST | `/api/v1/copilot/query` | bearer | One read-only tool result, with every answer number checked against that result |
| GET | `/api/v1/pipelines/runs` | bearer | `replay.run_history` |
| GET | `/api/v1/pipelines/batches` | bearer | `silver.publish_batches`, `bronze.ingest_batches` |
| GET | `/api/v1/pipelines/replay` | bearer | `replay.checkpoint` and the next `replay.batches` row |
| GET | `/api/v1/pipelines/replay/progress` | bearer | Live Reset or Inject step progress from `replay.progress`. Inject until also reports `batches_completed` and `batches_total` |
| POST | `/api/v1/pipelines/replay/next` | bearer | Loads the next `injected=FALSE` batch from `replay.batches` and sets that flag to TRUE |
| POST | `/api/v1/pipelines/replay/until` | bearer | Injects batches until `batch_number`. The number must be higher than the injected count |
| POST | `/api/v1/pipelines/replay/reset` | bearer | Clears replay warehouse rows, sets every `injected` flag to FALSE, and returns the checkpoint to sequence 0 |
| GET | `/api/v1/data-quality/violations` | bearer | `silver.quarantine` |

`/health` returns **503** when Postgres cannot be reached. KPI, order, delivery-risk, and alert routes return **404** when Gold is not published. Delivery risk also returns **404** when the current snapshot has no score publish. Alerts return **404** when `gold.business_alerts` is missing, and an empty `alerts` list when no alert is stored. An unknown `order_id` on the order route returns **404**. An unknown `alert_id` returns **404**. Recommendations return **404** when `gold.ai_recommendations` is missing, and an empty `recommendations` list when none are stored. An unknown recommendation id returns **404**. Approve and reject return **409** unless the status is `pending_review`. Assign returns **409** unless the status is `approved`. A blank reviewer or rationale returns **422**. An unpublished replay catalog returns `"status": "missing"` and an empty run list. A later snapshot keeps stored alerts, recommendations, and decisions.

## Examples

`GET /`

```json
{"service":"supplychainiq","status":"shell"}
```

`GET /health`

```json
{"status":"ok","database":"ok","snapshot_at":"2026-12-16T13:55:37.615022Z"}
```

`GET /api/v1/session`

```json
{"authenticated":true}
```

`GET /api/v1/kpis`

Query: `market`, `shipping_mode`. With no filter, `totals` are the published snapshot. With a filter, `totals` are the sums of the matching slices and `snapshot_at` stays the published timestamp. The checked response had 8 slices. One is shown here.

```json
{
  "snapshot_at": "2026-12-16T13:55:37.615022Z",
  "run_id": 4,
  "silver_fingerprint": "8fc1b95b4d58071fd8b23a066ce7ebd6c9a4cb6d678dee5d5eebc691166a5263",
  "market": null,
  "shipping_mode": null,
  "totals": {
    "orders": 1019,
    "units": 6668,
    "revenue": "532993.52",
    "profit": "63179.56",
    "outcome_count": 3000,
    "late_count": 1546,
    "late_shipping_rate": "0.51533333"
  },
  "slices": [
    {
      "market": "LATAM",
      "shipping_mode": "First Class",
      "orders": 124,
      "units": 820,
      "revenue": "61074.67",
      "profit": "7484.17",
      "outcome_count": 356,
      "late_count": 342,
      "late_shipping_rate": "0.96067416"
    }
  ]
}
```

`GET /api/v1/charts`

Query: `market`, `shipping_mode`, `order_region`, `order_status`, `date_from`, `date_to`. Pandas rolls the published grains up to late rate by shipping mode, scheduled vs real days, monthly orders, profit, and late rate, and revenue and profit by region. Market and shipping mode use the market×mode, monthly, and region grains. Region, status, and dates use `gold.chart_daily`, filtered by order date. The web app uses this payload for the Overview and Order & Logistics charts, and those charts follow the filter bar.

`GET /api/v1/orders?limit=1`

Query: `market`, `shipping_mode`, `order_region`, `order_status`, `date_from`, `date_to`, `limit`, `offset`.

```json
{
  "snapshot_at": "2026-12-16T13:55:37.615022Z",
  "total": 1019,
  "limit": 1,
  "offset": 0,
  "orders": [
    {
      "order_id": 1,
      "order_date": "2015-01-01",
      "customer_id": 11599,
      "order_status": "CLOSED",
      "shipping_mode": "Standard Class",
      "market": "LATAM",
      "order_region": "Central America",
      "order_country": "México",
      "item_count": 1,
      "units": 1,
      "revenue": "239.98",
      "profit": "88.79",
      "days_for_shipment_scheduled": 4,
      "source_batch_id": "transactions_order_2015-01-01_0001"
    }
  ]
}
```

`GET /api/v1/orders/1`

An order with no shipping outcome yet returns `"outcomes": []`.

```json
{
  "snapshot_at": "2026-12-16T13:55:37.615022Z",
  "order": {
    "order_id": 1,
    "order_date": "2015-01-01",
    "customer_id": 11599,
    "order_status": "CLOSED",
    "shipping_mode": "Standard Class",
    "market": "LATAM",
    "order_region": "Central America",
    "order_country": "México",
    "item_count": 1,
    "units": 1,
    "revenue": "239.98",
    "profit": "88.79",
    "days_for_shipment_scheduled": 4,
    "source_batch_id": "transactions_order_2015-01-01_0001"
  },
  "items": [
    {
      "order_item_id": 1,
      "product_card_id": 957,
      "shipping_mode": "Standard Class",
      "order_item_quantity": 1,
      "order_item_total": "239.98",
      "order_profit": "88.79",
      "sales": "299.98",
      "days_for_shipment_scheduled": 4,
      "source_batch_id": "transactions_order_2015-01-01_0001"
    }
  ],
  "outcomes": [
    {
      "order_item_id": 1,
      "shipping_date": "2015-01-03",
      "shipping_mode": "Standard Class",
      "days_for_shipping_real": 2,
      "delivery_status": "Advance shipping",
      "late_delivery_risk": false,
      "source_batch_id": "transactions_shipping_outcome_2015-01-03_0001"
    }
  ]
}
```

`GET /api/v1/predictions/delivery-risk?limit=1`

Query: `market`, `shipping_mode`, `order_status`, `date_from`, `date_to`, `above_threshold`, `order_id`, `limit`, `offset`. Scores are published for the current snapshot by `python3 pipelines/gold/score_delivery_risk.py`. An order is included when it has no shipping outcome yet and its status is not `CANCELED`. `order_status`, `date_from`, and `date_to` filter the published rows the same way as `/api/v1/orders`. The score is the market × mode late rate when that slice has at least `min_sample_size` outcomes (30); otherwise it is the shipping-mode rate. `above_threshold` is true when the score is greater than the snapshot late rate. Rows are ordered by score, then revenue, then order id. The checked call:

```json
{
  "snapshot_at": "2026-12-18T10:19:21.289622Z",
  "model_version": "shipping_mode_late_rate_v1",
  "min_sample_size": 30,
  "threshold_rule": "risk_score_gt_snapshot_late_rate",
  "threshold_rate": "0.51533333",
  "total": 322,
  "above_threshold_total": 124,
  "limit": 1,
  "offset": 0,
  "predictions": [
    {
      "order_id": 1430,
      "order_date": "2015-01-21",
      "market": "LATAM",
      "shipping_mode": "First Class",
      "revenue": "1072.39",
      "risk_score": "0.96437659",
      "baseline_scope": "market_mode",
      "baseline_outcome_count": 393,
      "baseline_late_count": 379,
      "above_threshold": true
    }
  ]
}
```

An order that already has a shipping outcome, such as order 1, returns `"total": 0` and an empty `predictions` list.

`GET /api/v1/alerts`

Stored alerts from `python3 pipelines/gold/detect_delay_anomaly.py`. The latest outcome batch is compared with earlier outcome batches on the overall late rate and on Standard Class. Each side needs at least 100 outcomes. A row is stored when the latest rate is more than 15 percentage points above that baseline. The same metric, scope, and batch does not add a second row. `snapshot_at` on the list is the current Gold snapshot. A later snapshot keeps the stored rows. The checked warehouse has no alert:

```json
{
  "snapshot_at": "2026-12-18T10:19:21.289622Z",
  "total": 0,
  "alerts": []
}
```

`GET /api/v1/alerts/{alert_id}`

Template incident report for one stored alert. `baseline_rate`, `observed_rate`, and `snapshot_at` are copied from that row. The handler does not divide late counts by outcome counts. `hypotheses[].label` is `hypothesis`. Backlog and capacity are not findings. The checked warehouse above has no alert, so this example shows the shape with stored rates that differ from `late_count / outcome_count` (those counts would be 0.1 and 0.25):

```json
{
  "report_kind": "template",
  "alert_id": 7,
  "snapshot_at": "2026-03-02T00:00:00Z",
  "run_id": 4,
  "detected_at": "2026-03-02T01:00:00Z",
  "severity": "high",
  "title": "Late shipping incident: Standard Class",
  "summary": "Stored alert 7 for snapshot 2026-03-02T00:00:00+00:00. The Standard Class late shipping rate in batch transactions_shipping_outcome_spike is 0.7 (50 late outcomes out of 200). Earlier outcome batches are 0.4 (100 late outcomes out of 1000). The metric is late_shipping_rate. The stored rule is observed_minus_baseline_gt_0_15. These rates are copied from the alert and are not recalculated from the counts.",
  "evidence": {
    "source": "gold.business_alerts",
    "metric": "late_shipping_rate",
    "scope": "shipping_mode:Standard Class",
    "baseline_rate": "0.4",
    "observed_rate": "0.7",
    "baseline_outcome_count": 1000,
    "observed_outcome_count": 200,
    "baseline_late_count": 100,
    "observed_late_count": 50,
    "batch_id": "transactions_shipping_outcome_spike",
    "threshold_rule": "observed_minus_baseline_gt_0_15",
    "min_sample_size": 100
  },
  "hypotheses": [
    {"label": "hypothesis", "statement": "Fulfilment backlog"},
    {"label": "hypothesis", "statement": "Capacity constraint"}
  ],
  "assumptions": [
    "baseline_rate and observed_rate are copied from gold.business_alerts. This report does not divide late counts by outcome counts.",
    "Counts are shipping-outcome rows stored on the alert. They are not confirmed distinct shipments.",
    "Statements labeled hypothesis are not findings. The alert does not establish a cause."
  ]
}
```

`GET /api/v1/recommendations`

Stored recommendations from `python3 pipelines/gold/publish_recommendations.py`. One row per alert. The same alert does not insert a second row, and publishing again does not change the stored row. `status` is `pending_review` until a person decides. `requires_human_approval` is true. Rates are copied from the alert. Saving a recommendation does not change shipping outcomes, orders, or prices. A later snapshot keeps the row. The checked warehouse has no alert, so the queue is empty:

```json
{
  "snapshot_at": "2026-12-18T10:19:21.289622Z",
  "total": 0,
  "recommendations": []
}
```

Shape for one stored alert. These rates are the stored alert values. The counts would imply 0.1 and 0.25. The row keeps 0.4 and 0.7:

```json
{
  "recommendation_id": 1,
  "alert_id": 7,
  "snapshot_at": "2026-03-02T00:00:00Z",
  "run_id": 4,
  "scope": "shipping_mode:Standard Class",
  "metric": "late_shipping_rate",
  "title": "Late shipping incident: Standard Class",
  "severity": "high",
  "summary": "Stored alert 7 for snapshot 2026-03-02T00:00:00+00:00. The Standard Class late shipping rate in batch transactions_shipping_outcome_spike is 0.7 (50 late outcomes out of 200). Earlier outcome batches are 0.4 (100 late outcomes out of 1000). The metric is late_shipping_rate. The stored rule is observed_minus_baseline_gt_0_15. These rates are copied from the alert and are not recalculated from the counts.",
  "evidence": [
    {
      "source": "gold.business_alerts",
      "metric": "late_shipping_rate",
      "scope": "shipping_mode:Standard Class",
      "baseline_rate": "0.4",
      "observed_rate": "0.7",
      "baseline_outcome_count": 1000,
      "observed_outcome_count": 200,
      "baseline_late_count": 100,
      "observed_late_count": 50,
      "batch_id": "transactions_shipping_outcome_spike",
      "threshold_rule": "observed_minus_baseline_gt_0_15",
      "min_sample_size": 100,
      "grain": "shipping_outcome"
    }
  ],
  "hypotheses": [
    {"label": "hypothesis", "statement": "Fulfilment backlog"},
    {"label": "hypothesis", "statement": "Capacity constraint"}
  ],
  "recommended_actions": [
    "Review the product categories and regions in the affected batch.",
    "Request fulfilment capacity information for this shipping scope."
  ],
  "assumptions": [
    "baseline_rate and observed_rate are copied from gold.business_alerts. This report does not divide late counts by outcome counts.",
    "Counts are shipping-outcome rows stored on the alert. They are not confirmed distinct shipments.",
    "Statements labeled hypothesis are not findings. The alert does not establish a cause.",
    "Recommended actions are proposals for a person to review. Saving this recommendation does not change shipping, orders, or prices."
  ],
  "status": "pending_review",
  "requires_human_approval": true,
  "created_at": "2026-03-02T02:00:00Z"
}
```

`POST /api/v1/recommendations/{id}/decision`

Body: `action` is `approve` or `reject`, plus `reviewer` and `rationale`. Only a stored `pending_review` row can be decided, including after a later snapshot. The handler copies that row's stored evidence into `gold.decision_history`. It does not divide late counts by outcome counts, and it does not change shipping outcomes, orders, or prices. Publishing recommendations again does not change the decision. The bearer token gates the route. The reviewer name is the body field.

`POST /api/v1/tasks`

Body: `recommendation_id`, `owner`, `due_date`, `reviewer`, and `rationale`. The recommendation must already be `approved`. The status becomes `assigned`, one open task is stored, and the history records `approved` → `assigned`. A rejected or pending recommendation returns **409**. A second task for the same recommendation returns **409**.

`GET /api/v1/recommendations/{id}` returns the recommendation, `decisions` in order, and `task` when one is stored.

`GET /api/v1/pipelines/runs`

Reads `replay.run_history` for the published profile. Newest run first. An unpublished catalog returns an empty list. The checked call found one run:

```json
{
  "total": 1,
  "limit": 1,
  "offset": 0,
  "runs": [
    {
      "at": "2026-12-18T10:19:38Z",
      "started_at": "2026-12-18T10:18:56Z",
      "status": "ok",
      "batch_id": "transactions_order_2015-01-18_0004",
      "release_seq": 7,
      "recovered": false,
      "watermark": "2015-01-24T10:18:00",
      "accepted_count": 1000,
      "quarantined_count": 0,
      "snapshot_at": "2026-12-18T10:19:21.289622+00:00",
      "stages": [
        {"name": "release", "status": "ok", "exit_code": null},
        {"name": "bronze", "status": "ok", "exit_code": null},
        {"name": "silver", "status": "ok", "exit_code": null},
        {"name": "gold", "status": "ok", "exit_code": null},
        {"name": "reconcile:pipeline", "status": "ok", "exit_code": null},
        {"name": "reconcile:freshness", "status": "ok", "exit_code": null}
      ],
      "error": null
    }
  ]
}
```

`GET /api/v1/pipelines/batches?limit=1`

Newest release first. `received_count` is the Silver batch row count. Quarantined rows are the rejected records. Totals cover the whole ledger, not only the page. The checked ledger had 7 batches:

```json
{
  "total": 7,
  "received_total": 7000,
  "accepted_total": 7000,
  "quarantined_total": 0,
  "limit": 1,
  "offset": 0,
  "batches": [
    {
      "batch_id": "transactions_order_2015-01-18_0004",
      "event_type": "order",
      "release_seq": 7,
      "received_count": 1000,
      "accepted_count": 1000,
      "quarantined_count": 0,
      "bronze_status": "accepted",
      "published_at": "2026-12-18T10:19:16Z"
    }
  ]
}
```

`GET /api/v1/pipelines/replay`

Reads `replay.checkpoint` and the next `replay.batches` row. Publish the catalog first with `python3 pipelines/replay/publish_replay_batches.py`. Each stored batch starts with `injected = FALSE`. Inject sets that flag to TRUE. Reset sets every flag back to FALSE. An unpublished catalog returns `"status": "missing"` and `"next_batch": null`. After publish and a reset, the demo profile is at sequence 0:

```json
{
  "profile": "anomaly_delay_spike",
  "status": "ready",
  "last_release_seq": 0,
  "last_batch_id": null,
  "watermark": null,
  "total_steps": 362,
  "released_count": 0,
  "updated_at": "2026-12-24T00:00:00Z",
  "next_batch": {
    "release_seq": 1,
    "batch_id": "transactions_order_2015-01-01_0001",
    "event_type": "order",
    "row_count": 1000,
    "watermark_after": "2015-01-06T20:50:00"
  }
}
```

`GET /api/v1/data-quality/violations`

Query: `batch_id`, `event_type`, `reason_code`, `limit`, `offset`. `reason_code` matches one entry in `reason_codes`. The row payload is not returned. The checked warehouse had no quarantined rows:

```json
{"total":0,"limit":50,"offset":0,"violations":[]}
```

## Copilot

`POST /api/v1/copilot/query` reads one published tool and returns a template answer. The question is not sent to SQL. Optional `tool` is one of `get_business_kpis`, `analyze_shipping_mode`, `get_high_risk_orders`, `investigate_anomaly`, or `get_recommendations`. With no `tool`, the question selects one of those tools. A blank question returns **422**.

Every number in `answer` is copied from the tool payload. `evidence` records the path, scope, grain, and source. `validation.status` is `matched` when those numbers equal the payload. If a draft number does not match, the draft is withheld and `answer_status` is `evidence_only`, with the matching figures only. Forecasts, scenario math, period comparison, and SQL in the question return `unsupported` and no figures. The route does not approve, assign, or change shipping, orders, or prices. `model_version` is `template`.

The checked snapshot answered the published totals. The same call’s evidence matched `GET /api/v1/kpis`:

```json
{
  "schema_version": "copilot_answer_v1",
  "model_version": "template",
  "prompt_version": "copilot_template_v1",
  "answer_status": "answered",
  "tool": "get_business_kpis",
  "answer": "Published orders are 1347. Units are 8984. Revenue is 713830.48. Profit is 83036.28. Late shipping rate is 0.51533333, from 1546 late outcomes out of 3000.",
  "validation": {"status": "matched", "checked_numbers": 7, "mismatches": []}
}
```

`Why did late shipping increase?` on that snapshot returned that the records do not establish a cause, and that no late-shipping alerts are stored. `What if we lower the late rate?` returned `unsupported` and no figures.

## Snapshot check

`GET /health` and both KPI calls returned `snapshot_at` `2026-12-16T13:55:37.615022Z`. The unfiltered KPI totals matched `gold.current_snapshot` for run 4:

| Field | Warehouse and API |
|---|---|
| orders | 1019 |
| units | 6668 |
| revenue | 532993.52 |
| profit | 63179.56 |
| outcome_count | 3000 |
| late_count | 1546 |
| late_shipping_rate | 0.51533333 |

The second KPI call, with no new Gold publish, returned the same `snapshot_at` and the same totals. After the next `python3 -m orchestration.run_once` or `./pipelines/gold/run_build_gold.sh`, the following KPI call must show the new `snapshot_at`.
