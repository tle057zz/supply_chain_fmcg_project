# SupplyChainIQ

## Intelligent Demand, Logistics & Decision Management Platform

**Document:** Project plan and technical specification  
**Version:** 1.0  
**Project duration:** 10 weeks (proposed)  
**Status:** Proposed implementation; existing source simulator and validation tests can be reused

---

## 1. Executive summary

SupplyChainIQ is an AI-powered supply chain control tower for a simulated e-commerce business. It transforms historical transaction and website activity data into continuously updated operational metrics, predictive insights, evidence-based recommendations and human-approved business actions.

The application is not intended to replace a full ERP, warehouse management system or transportation management system. Its initial scope is downstream supply chain intelligence: customer demand, order monitoring, logistics performance, sales and profitability.

The project demonstrates an integrated data product rather than a standalone dashboard or machine learning notebook.

### 1.1 Business objectives

| Business question | System capability |
|---|---|
| What happened? | Monitor operational and financial KPIs. |
| Why did it happen? | Investigate anomalies and contributing factors. |
| What is likely to happen? | Predict shipping risks and forecast order demand. |
| What should we do? | Generate evidence-based recommendations. |
| What if we change something? | Simulate business decisions using explicit assumptions. |
| Did the action work? | Track approved actions and subsequent performance. |

### 1.2 Target users

| User | Main responsibilities in the application |
|---|---|
| Supply chain manager | Monitor overall performance and approve operational actions. |
| Logistics manager | Review shipment risks, investigate delays and prioritize orders. |
| Demand planner | Review demand forecasts and prepare fulfilment requirements. |
| Commercial analyst | Analyse sales, profitability, discounts and market performance. |
| Data engineer | Monitor pipeline execution, data quality and recovery. |

### 1.3 Project success criteria

- Automatically process new simulated data without manual CSV uploads.
- Detect and isolate invalid records while preserving valid business anomalies.
- Publish consistent, traceable KPIs through an API and web application.
- Evaluate predictive models against simple baselines without future-data leakage.
- Generate AI recommendations grounded in verified data.
- Allow users to review, approve, reject and assign recommended actions.
- Demonstrate reproducible end-to-end processing, testing and deployment.

---

## 2. Original datasets and business contribution

### 2.1 Sources

- Kaggle: [DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS](https://www.kaggle.com/datasets/shashwatwork/dataco-smart-supply-chain-for-big-data-analysis/data)
- Original dataset publication: [DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS — Mendeley Data](https://data.mendeley.com/datasets/8gx2fvg2k6/5)

| File | Approximate size | Role |
|---|---|---|
| `DataCoSupplyChainDataset.csv` | 180,519 rows, 53 columns | Historical order-item transactions and shipping outcomes. |
| `tokenized_access_logs.csv` | 469,977 rows, 8 columns | E-commerce browsing activity and potential demand signals. |
| `DescriptionDataCoSupplyChain.csv` | Data dictionary | Column definitions, validation rules, documentation and AI context. |

The dimensions above are the previously discussed dataset profile; verify them against the downloaded files before ingestion. The data dictionary may also be supplied under a slightly different filename in different distributions.

### 2.2 Transaction dataset

The transaction dataset represents the historical commercial operation of the simulated business.

| Source fields | Derived information | Business use |
|---|---|---|
| Order ID, Order Item ID, order date, Order Status | Order volume and order lifecycle | Order monitoring |
| Product Name, Product Card ID, Category Name, Order Item Quantity | Product and category demand | Demand planning |
| Sales, Order Item Total, Order Item Discount | Revenue and discount metrics | Commercial analysis |
| Order Profit Per Order, Benefit per order, Order Item Profit Ratio | Profit and profitability | Margin analysis |
| Shipping Mode, Days for shipment (scheduled), Days for shipping (real) | Shipping commitments and observed performance | Logistics monitoring |
| Delivery Status, Late_delivery_risk | Historical shipping outcome labels | Risk model training and evaluation |
| Market, Order Region, Order Country | Regional and market performance | Market prioritization |
| Customer ID, Customer Segment | Aggregated customer behavior | Customer segmentation |

Validate financial definitions and field granularity using the original data dictionary before aggregating. Do not assume that every field containing the word `order` is additive at item level. Distinct orders must be counted by Order ID, not by CSV row count.

### 2.3 Website access logs

The access logs represent online browsing activity and can potentially serve as an additional source of demand signals.

| Source information | Derived information | Business use |
|---|---|---|
| Product and category | Product/category page views | Product interest monitoring |
| Date and hour | Daily and hourly browsing patterns | Demand trend analysis |
| Department | Department-level popularity | Commercial planning |
| URL | Page-level traffic | Product engagement analysis |
| IP address, if present | Limited traffic information | Exclude or anonymize for the public demo |

Integration should use validated shared product/category mappings and overlapping dates. Aggregate browsing activity by product or category and date before joining it to transaction aggregates. Avoid many-to-many joins that inflate sales or page views.

There is no established shared visitor-to-customer identifier in the proposed design. Do not claim individual customer conversion tracking or a causal relationship between page views and purchases. Retain website traffic as a forecasting feature only if chronological backtesting shows measurable improvement.

### 2.4 Data dictionary

Use the dictionary to define source-to-target mappings, business meanings, accepted values, data types, nullability, units, KPI definitions and privacy classification. It may also be indexed as an optional retrieval source for the AI assistant.

### 2.5 Data limitations and optional extensions

| Capability | Original dataset support | Additional information required |
|---|---|---|
| Sales and profitability | Strong, subject to field validation | Consistent financial definitions |
| Historical shipping performance | Strong for recorded shipping outcomes | Actual delivery timestamps for true delivery SLA analysis |
| Demand forecasting | Partial | Sufficient history, stock availability, promotion and seasonality data |
| Website interest analysis | Supported | Validated product and date mapping |
| Inventory management | Insufficient | Stock balances, stock movements, reservations |
| Procurement and supplier management | Insufficient | Purchase orders, supplier lead times and reliability |
| Warehouse planning | Insufficient | Capacity, staffing and fulfilment events |
| Shipping cost optimization | Insufficient | Carrier rates, actual costs and service constraints |
| Route optimization | Insufficient | Origin locations, route networks, fleet and capacity data |

The dataset is historical, and some shipping relationships may reflect deterministic or synthetic data-generation rules. It is suitable for demonstrating engineering and decision workflows, but does not establish real-world model effectiveness.

Optional synthetic extensions, introduced only after the MVP:

- `inventory`: product ID, warehouse ID, on-hand quantity, safety stock, reserved quantity.
- `suppliers`: supplier ID, lead time, reliability.
- `purchase_orders`: product ID, supplier ID, quantity, expected receipt date.
- `warehouses`: location and capacity.
- `shipping_costs`: market, shipping mode, unit cost.
- `business_constraints`: budget, service targets, operational capacity.

Label synthetic data, assumptions, forecasts and historical observations separately throughout the system.

---

## 3. Web application: product requirements

### 3.1 Executive Overview

**Purpose:** Provide managers with a concise view of business performance and issues requiring attention.

- Revenue, profit, distinct orders, units ordered and average order value.
- Historical late shipping rate and period-over-period changes.
- Performance by market, region, category and shipping mode.
- Active business alerts and pending recommendations.
- Date, region, product and shipping-mode filters.
- Drill-down into supporting records and metric definitions.
- Last successful refresh timestamp and data freshness indicator.

**Data contribution:** Transaction records and warehouse aggregates.

**Decision enabled:** Identify underperforming business segments and prioritize investigation.

### 3.2 Order & Logistics Intelligence

**Purpose:** Monitor order activity, shipping performance and predicted shipping risks.

- Search and filter orders by ID, status, date, market and shipping mode.
- Compare scheduled and observed shipping durations for completed outcomes.
- Display historical late-rate trends and high-risk incoming orders.
- Show model version, scoring timestamp and key predictive factors.
- Prioritize review by calibrated risk and order value.
- Create investigation tasks or associate orders with an existing incident.

**Data contribution:** Transaction records, shipping commitments, historical outcomes and derived ML features.

**Decision enabled:** Review high-risk orders and investigate shipping problems before they worsen.

**Constraint:** The source does not establish live carrier GPS, route tracking or actual customer receipt timestamps. Do not present simulated shipping status as a live carrier feed.

### 3.3 Demand Intelligence & Planning

**Purpose:** Estimate future recorded order demand and identify emerging changes in product interest.

- Historical daily and weekly units ordered by product and category.
- Website browsing trends where coverage and mapping permit.
- Forecasts for the next 7, 14 and 30 days.
- Forecast intervals, historical forecast error and demand alerts.
- Comparison of sales-only and sales-plus-traffic forecasting models.
- Export forecast tables for planning.

**Data contribution:** Transaction quantities, order dates, product/category mappings and aggregated website traffic.

**Decision enabled:** Prepare fulfilment resources and review stock requirements. Actual replenishment quantities require inventory and supplier inputs.

### 3.4 Sales & Profitability

**Purpose:** Identify profitable and underperforming products, markets and customer segments.

- Revenue and profit by time period, product, category and market.
- Margin, discounts and order-value analysis.
- High-revenue but low-profit product identification.
- Optional RFM customer segmentation.
- AI-generated summaries of major commercial changes.

**Data contribution:** Transaction sales, profit, quantity, discount and customer segment fields.

**Decision enabled:** Investigate pricing, discounting and product priorities. Historical associations do not establish causal effects of discount changes.

### 3.5 AI Decision Center

**Purpose:** Convert verified analytics and predictive signals into actionable business recommendations.

- Automatically generated incident reports with evidence and severity.
- Prioritized recommendations and clearly stated assumptions.
- Supporting KPIs, affected segments, records and model outputs.
- Natural-language copilot backed by predefined analytical tools.
- Approve, reject, assign and close recommendations.
- Decision history and follow-up performance tracking.
- Optional scenario simulation with explicit cost and capacity assumptions.

**Data contribution:** Gold metrics, business alerts, model predictions, forecasts and optional policy documentation.

**Decision enabled:** Decide which operational actions should be investigated or implemented.

### 3.6 Data Operations Center

**Purpose:** Provide observability and recovery controls for data engineers.

- Pipeline execution history, status, durations and errors.
- Received, accepted, rejected and deduplicated record counts.
- Data quality incidents, schema drift and quarantined records.
- Data freshness and batch lineage.
- Retry and controlled replay of failed batches.
- Model evaluation, drift indicators and last training timestamp.

**Data contribution:** Pipeline metadata, validation results, model registry metadata and simulator manifests for evaluation.

### 3.7 Navigation and release priorities

| Page or module | Priority | MVP scope |
|---|---|---|
| Executive Overview | P1 | Core KPI cards, trends, filters |
| Order & Logistics Intelligence | P1 | Historical metrics and risk-ranked orders |
| AI Decision Center | P1 | Incident investigation and recommendation review |
| Data Operations Center | P1 | Batch health, validation and replay visibility |
| Sales & Profitability | P2 | Category and market analysis |
| Demand Intelligence & Planning | P2 | Baseline forecast and optional clickstream features |
| Decision Simulator | P2 | One transparent cost-benefit scenario |
| Customer segmentation and optimization | P3 | Optional extensions |

---

## 4. System architecture

```mermaid
flowchart TD
    A[DataCo transactions] --> S[Historical source simulator]
    B[Website access logs] --> S
    D[Data dictionary] --> V[Validation and data contracts]
    S --> O[Airflow orchestration]
    O --> R[Bronze raw storage]
    R --> V
    V --> Q[Quarantine]
    V --> C[Silver clean data]
    C --> G[Gold warehouse and feature tables]
    G --> M[ML inference and forecasting]
    G --> X[Business anomaly detection]
    G --> E[Evidence retrieval]
    M --> E
    X --> E
    E --> AI[AI investigation and recommendations]
    AI --> RV[Recommendation validation]
    G --> DB[Serving database]
    M --> DB
    X --> DB
    RV --> DB
    Q --> DB
    DB --> API[FastAPI backend]
    API --> UI[Next.js web application]
    UI --> H[Human approval and action tracking]
    H --> API
```

### 4.1 Responsibilities by layer

| Layer | Responsibility |
|---|---|
| Source simulator | Replay historical source records as incremental events. |
| Orchestrator | Coordinate dependencies, schedules, retries and recovery. |
| Bronze | Preserve immutable source records and metadata. |
| Silver | Standardize, validate, deduplicate and reconcile records. |
| Gold | Provide dimensional models, verified KPIs and feature tables. |
| ML | Produce risk scores, forecasts and anomaly scores. |
| AI | Retrieve evidence, explain findings and propose actions. |
| Backend | Serve data, enforce authorization and manage decision workflows. |
| Frontend | Present metrics, investigations and interactive management tools. |

The application should read published data and model outputs from the backend. It should not run expensive transformations or model training directly in user requests.

---

## 5. Data engineering and automation

### 5.1 Existing simulator baseline

The previously developed SupplyChainIQ simulator provides a starting point:

- 180,519 historical transaction rows and 53 columns.
- 181 chronological batches, typically 1,000 records per batch.
- Anomaly injection across selected early batches.
- Ground-truth manifests and automated pytest checks.
- Example delivery-delay spike in batch 0006.

These are previously reported project results, not independently re-tested for this document. Reuse the implementation and rerun tests before extending it.

### 5.2 Source replay design

Historical CSV files are not real-time operational feeds. Simulate source arrivals while preserving original event dates and introducing a separate replay clock.

- Release the next batch automatically or via a controlled demo trigger.
- Store source batch ID, checksum, schema version, event time and ingestion time.
- Make replay deterministic and restartable using a persisted checkpoint.
- Split order creation from subsequent shipping outcomes. At order creation, hide actual shipping duration, outcome and late-risk labels; release them only at an appropriate simulated outcome time.
- Release access logs incrementally according to their own event timestamps.
- Advance a simulation watermark and calculate metrics as of that watermark, not the current wall-clock date.
- Keep ground-truth anomaly manifests out of runtime detection features; use them for testing and evaluation only.
- Use separate clean and anomaly-injected replay profiles.

### 5.3 Bronze, Silver and Gold

| Stage | Inputs | Processing | Outputs |
|---|---|---|---|
| Bronze | Source files or released events | Immutable ingestion and metadata capture | Raw Parquet or object storage |
| Silver | Bronze records | Type casting, standardization, validation, deduplication | Clean order, outcome and traffic tables; quarantine |
| Gold | Silver tables | dbt transformations, joins, aggregations and feature creation | Star schema, metrics, forecasts inputs and feature tables |

Use idempotent keys and transactional writes so a retry cannot double-count sales or create duplicate alerts. Publish warehouse outputs only after required quality checks pass.

### 5.4 Data quality and business anomaly rules

| Condition | Classification | Response |
|---|---|---|
| Missing Order ID | Invalid record | Quarantine |
| Negative order quantity | Invalid under source contract | Quarantine unless documented returns are supported |
| Duplicate Order Item ID | Data quality incident | Deduplicate exact copies; quarantine conflicts |
| Unexpected additional column | Schema drift | Alert, retain raw data, apply compatibility policy |
| Missing required column | Breaking schema change | Block affected batch |
| Invalid date or unknown required code | Data quality incident | Quarantine |
| Previously processed batch | Replay/duplicate | Skip or perform controlled reprocessing |
| Stale source data | Operational incident | Alert and expose stale-data status |
| Large increase in late shipping rate | Business anomaly | Preserve valid records; create business alert |
| Database or service unavailable | Pipeline failure | Retry with backoff and record failure |

Existing anomaly fixtures include 20 missing order IDs, 15 negative quantities, 10 duplicate order items, a schema drift scenario and 100 delivery-delay modifications. Counts may overlap or occur in separate batches; reconcile them at the record and manifest level rather than assuming they belong to one batch.

### 5.5 Warehouse design

Use a dimensional model with explicitly defined grain and keys.

```mermaid
flowchart LR
    DT[dim_date] --> F[fact_order_items]
    C[dim_customer] --> F
    P[dim_product] --> F
    MK[dim_market_region] --> F
    O[fact_orders] --> F
    DT --> S[fact_shipping_outcomes]
    O --> S
    SM[dim_shipping_mode] --> S
    DT --> T[fact_web_traffic_daily]
    P --> T
```

| Table | Proposed grain and purpose |
|---|---|
| `dim_date` | One calendar day |
| `dim_product` | One product, with category/department attributes |
| `dim_customer` | One pseudonymized customer |
| `dim_market_region` | One validated market/region combination |
| `dim_shipping_mode` | One shipping-mode code |
| `fact_orders` | One order, deduplicated and reconciled from source items |
| `fact_order_items` | One order item; line-level quantity and monetary measures |
| `fact_shipping_outcomes` | One order-level outcome if consistent within each order; otherwise use validated item-level grain |
| `fact_web_traffic_daily` | One date and validated product/category mapping |
| `fact_daily_kpi` | One day and configured business grouping |
| `feature_delivery_risk` | One prediction entity and point-in-time snapshot |
| `fact_delivery_predictions` | One entity, prediction timestamp and model version |
| `fact_demand_forecasts` | One forecast issue date, target period and product/category |
| `dq_violations` | One detected validation incident |
| `pipeline_runs` | One pipeline/task execution |
| `business_alerts` | One detected business incident |
| `ai_recommendations` | One versioned recommendation |
| `decision_history` | One decision or status transition |
| `action_tasks` | One assigned follow-up action |

### 5.6 Core KPI definitions

| KPI | Definition / guardrail |
|---|---|
| Orders | Count distinct Order ID at the selected scope. |
| Units ordered | Sum validated order-item quantities, with cancellation handling documented. |
| Revenue | Sum a validated net line-level sales measure; document inclusion/exclusion of cancelled orders. |
| Profit | Sum validated additive profit measures; reconcile with source. |
| Profit margin | Total profit divided by total revenue; guard against zero denominator. |
| Average order value | Eligible revenue divided by eligible distinct orders. |
| Late shipping rate | Late eligible outcome entities divided by all eligible outcome entities; exclude unknown outcomes and define cancelled-order treatment. |
| High-risk orders | Count distinct open simulated orders above a documented risk threshold. |
| Data acceptance rate | Accepted records divided by received records, with deduplication separately reported. |
| Forecast error | MAE/WAPE calculated on held-out observed demand. |

Maintain a metric catalog specifying grain, filters, units, denominators, version and owner. Do not call shipment duration a confirmed customer delivery SLA without supporting delivery data.

---

## 6. Machine learning pipeline

### 6.1 Late shipping risk prediction (P1)

**Objective:** Estimate the probability that an incoming simulated order will miss its scheduled shipping target.

**Candidate approaches:** Historical shipping-mode risk baseline, logistic regression, random forest and gradient-boosted trees (e.g., XGBoost).

| Feature | Available at order creation? |
|---|---|
| Shipping mode | Yes, if assigned at creation |
| Scheduled shipping days | Yes, if commitment is known |
| Order date, product/category, market | Yes |
| Order value and quantity | Yes, if captured at creation |
| Historical delay rates | Yes, only from outcomes available before scoring |
| Actual shipping days | No |
| Actual shipping date | No |
| Delivery Status | No |
| Late_delivery_risk | Target only |
| Final order status or final profit | Not unless demonstrably available at scoring time |

Train and test chronologically, with no order split across partitions. Compute historical features using only earlier available outcomes. Compare against simple baselines because the dataset may have deterministic shipping rules.

Metrics: PR-AUC, ROC-AUC where useful, recall, precision, calibration, Brier score and segment-level performance. Choose an alert threshold based on review capacity and false-positive/false-negative trade-offs.

### 6.2 Business anomaly detection (P1)

Detect unexpected changes in late shipping rates, order volume, revenue or profit. Start with transparent rolling baselines, minimum sample sizes and rule-based thresholds. Consider Isolation Forest only if it provides measurable improvement.

Output an alert with metric, scope, baseline, observed value, sample size, severity, detection time and evidence references.

Evaluate detection precision, recall and detection latency against clean and injected replay scenarios. Keep business anomalies separate from invalid data.

### 6.3 Demand forecasting (P2)

Forecast recorded order quantities by category or product for the next 7, 14 and 30 days.

- Start with seasonal naive and moving-average baselines.
- Compare SARIMA or gradient-boosted models if enough history exists.
- Use lagged quantities, rolling aggregates, calendar features and optional lagged browsing activity.
- Perform rolling-origin backtesting with point-in-time feature availability.
- Report MAE, WAPE where the denominator is nonzero, bias and prediction intervals where feasible.
- Handle sparse products and incomplete history explicitly; fall back to category-level forecasts when necessary.

Recorded orders are a proxy for demand, not a complete measure of unmet demand. Stockouts and lost sales are not observed in the original dataset.

### 6.4 Customer segmentation (P3)

Optional RFM analysis based on recency, frequency and monetary value, using distinct orders and pseudonymized customers. Compare rule-based segmentation with clustering only if business interpretation and stability justify the additional complexity.

### 6.5 MLOps

```mermaid
flowchart TD
    A[Validated labeled history] --> B[Point-in-time features]
    B --> C[Train candidate]
    C --> D[Chronological evaluation and baseline comparison]
    D --> E{Pass acceptance gates?}
    E -->|Yes| F[Register and promote model]
    E -->|No| G[Retain baseline or current model]
    F --> H[Batch inference]
    G --> H
    H --> I[Publish predictions]
    I --> J[Monitor drift and realized outcomes]
    J --> K{Retraining warranted?}
    K -->|Yes| C
    K -->|No| H
```

Use MLflow or a lightweight equivalent to record versions, training data ranges, code version, features, metrics and artifacts. Retrain only when enough new outcomes are available or a documented performance/drift trigger is met. Monitor the active model without silently replacing it.

---

## 7. AI decision-support pipeline

### 7.1 Responsibilities

The LLM interprets verified business evidence. It does not calculate authoritative financial metrics, manufacture causal explanations or automatically execute operational decisions.

```mermaid
flowchart LR
    A[Business alert] --> B[Context builder]
    K[Verified KPIs] --> B
    M[Predictions and forecasts] --> B
    B --> C[LLM investigation]
    C --> V[Structured output validation]
    V --> D[Decision Center]
    D --> H[Human approval]
    H --> T[Assigned action]
    T --> R[Outcome review]
```

### 7.2 Copilot tools

Implement typed, authenticated, read-only analytical tools with bounded results. Any action creation requires explicit user authorization through the backend.

| Tool | Purpose |
|---|---|
| `get_business_kpis()` | Retrieve certified metrics by date and scope. |
| `compare_periods()` | Calculate verified period-over-period changes. |
| `get_high_risk_orders()` | Retrieve eligible model predictions. |
| `analyze_shipping_mode()` | Break down performance by mode and segment. |
| `get_demand_forecast()` | Retrieve forecasts, intervals and model metadata. |
| `investigate_anomaly()` | Retrieve incident details and supporting evidence. |
| `simulate_scenario()` | Run deterministic scenario calculations. |
| `generate_report()` | Assemble verified management findings. |
| `create_recommendation()` | Save a proposal for human review through a controlled workflow. |

Use SQL/Python for calculations. Add optional retrieval-augmented generation (RAG) for the data dictionary, approved policies and historical incident reports after the structured tools work reliably.

### 7.3 Structured recommendation contract

```json
{
  "recommendation_id": "REC-DEMO-001",
  "alert_id": "ALT-DEMO-001",
  "title": "Investigate Standard Class shipping deterioration",
  "severity": "high",
  "summary": "The late shipping rate increased in the affected replay batch.",
  "evidence": [
    {"metric": "late_shipping_rate", "baseline": 0.3873, "observed": 0.5594, "sample_size": 581, "grain": "source_record", "source": "gold_shipping_metrics", "context": "simulation comparison"}
  ],
  "hypotheses": ["Fulfilment backlog", "Capacity constraint"],
  "recommended_actions": ["Review affected product categories and regions", "Request fulfilment capacity information"],
  "assumptions": ["Source records may not correspond to distinct shipments"],
  "status": "pending_review",
  "requires_human_approval": true
}
```

This is an illustrative schema and scenario, not an actual operational recommendation.

### 7.4 Validation and guardrails

- Require structured output conforming to a versioned schema.
- Validate numerical claims against retrieved tool outputs, including date, scope and grain.
- Require evidence references and distinguish facts from hypotheses.
- Do not claim causal mechanisms unsupported by the available records.
- Enforce access control, query limits and privacy filtering.
- Treat retrieved content as untrusted input rather than instructions.
- Record model version, prompt version, evidence, latency and processing status.
- Use templates or an evidence-only report when the LLM fails or evidence is insufficient.
- Deduplicate recommendations for the same incident and prevent uncontrolled repeated calls.
- Evaluate factual accuracy, evidence coverage, numerical correctness and action usefulness with a small regression test set.

### 7.5 Decision lifecycle

`DETECTED → INVESTIGATING → PENDING_REVIEW → APPROVED / REJECTED → ASSIGNED → COMPLETED → EVALUATED`

Store reviewer, rationale, timestamps, owner, due date, linked evidence and before/after metrics. A recommendation approval creates an internal task; it does not automatically change external shipping, inventory or pricing systems. Subsequent observations alone do not prove the approved action caused an improvement.

---

## 8. Decision simulation and example business workflow

### 8.1 Demonstration: shipping-delay spike

Previously reported simulator fixture for batch 0006, Standard Class:

| Metric | Original | After injection |
|---|---:|---:|
| Source records | 581 | 581 |
| Late records | 225 | 325 |
| Late-record rate | 38.73% | 55.94% |

The change is approximately 17.21 percentage points, with 100 additional late records. These are source-record counts from the existing replay fixture, not verified distinct shipment counts. The original-versus-injected comparison is a test reference; the runtime detector must rely only on available observations and its historical baseline.

Example end-to-end flow:

1. Simulator releases new order and eligible outcome events.
2. Ingestion records the batch and performs validation.
3. Valid data updates Silver and Gold tables.
4. Anomaly detection flags the increase in late shipping rate.
5. The ML pipeline scores open orders using only available features.
6. The AI engine retrieves affected categories, regions and verified metrics.
7. It produces an incident report, hypotheses and proposed investigation actions.
8. A manager reviews the evidence and tests a hypothetical intervention.
9. The manager approves or rejects a recommendation and assigns a task.
10. Later replay events update performance and support follow-up evaluation.

### 8.2 Shipping improvement simulator

A simple scenario tool estimates the financial implications of a hypothetical improvement.

Inputs:

- Number of eligible shipments (user-provided or validated aggregate).
- Current late shipping rate.
- Target late shipping rate.
- Assumed cost per late shipment.
- Assumed intervention cost.

Calculations:

```text
Expected late shipments avoided = N × max(0, current_rate - target_rate)
Potential gross savings = expected late shipments avoided × cost_per_late_shipment
Estimated net benefit = potential gross savings - intervention_cost
```

Rates are decimal fractions. Preserve precision in financial calculations and round only for display. Flag targets above the current rate as non-improvements.

Example using hypothetical assumptions: N = 581 distinct eligible shipments, current rate = 55.94%, target rate = 35%, cost per late shipment = $25, intervention cost = $1,500.

- Expected avoided late shipments: approximately 121.66.
- Estimated gross savings: $3,041.54.
- Estimated net benefit: $1,541.54.

These amounts are scenario outputs, not measured savings or estimates of a proven intervention effect. Currency and costs are assumed; the original dataset does not provide verified intervention costs or the evidence needed to assert the target is attainable.

Future scenario extensions: shipping service policies, fulfilment capacity, discount policy and inventory replenishment, subject to additional data and constraints.

---

## 9. Orchestration and operational workflow

### 9.1 Proposed Airflow DAGs

| DAG | Trigger | Responsibilities |
|---|---|---|
| `data_ingestion_dag` | Scheduled replay or manual demo trigger | Release source batch, check checksum, ingest Bronze. |
| `data_transformation_dag` | Successful ingestion | Validate, publish Silver, run dbt Gold models and tests. |
| `ml_inference_dag` | Published Gold snapshot | Score open orders, detect anomalies and generate eligible forecasts. |
| `ml_training_dag` | Scheduled evaluation or drift trigger | Train, evaluate and promote candidates only if accepted. |
| `ai_decision_dag` | New incident or scheduled report | Retrieve evidence, generate and validate recommendations, publish reports. |

Use dependency-based triggers rather than fixed assumptions about task completion time. A single initial DAG may orchestrate the MVP; split it into specialized DAGs when the project needs independent scheduling and ownership.

### 9.2 Reliability requirements

- Idempotent processing and unique batch/run keys.
- Retry transient failures with backoff; stop on breaking data-contract failures.
- Publish coherent snapshots; do not silently mix stale and fresh outputs.
- Preserve lineage from raw records through metrics and recommendations.
- Record checkpoints, errors, processed counts and rejected counts.
- Support replay, backfill and recovery after a failed run.
- Expose data and model freshness to application users.
- Limit duplicate alerts and LLM spending.

### 9.3 Automated reporting

Generate a daily or simulated-period management brief containing KPI changes, major incidents, affected business segments, forecast changes, open recommendations and limitations. Optional notifications may be added after the in-app reporting workflow is complete.

---

## 10. Backend and API design

Use FastAPI with typed request and response schemas. All APIs enforce authorization, validate filters and return snapshot timestamps, data provenance and pagination as appropriate.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/kpis` | Executive metrics and date/segment filters |
| GET | `/api/v1/orders` | Paginated order list |
| GET | `/api/v1/orders/{order_id}` | Order details and available outcomes |
| GET | `/api/v1/logistics/performance` | Shipping metrics and breakdowns |
| GET | `/api/v1/predictions/delivery-risk` | Risk-ranked eligible orders |
| GET | `/api/v1/forecasts/demand` | Forecasts and intervals |
| GET | `/api/v1/analytics/profitability` | Sales and margin analysis |
| GET | `/api/v1/alerts` | Active business alerts |
| GET | `/api/v1/alerts/{alert_id}` | Incident evidence and history |
| GET | `/api/v1/recommendations` | Review queue |
| POST | `/api/v1/recommendations/{id}/decision` | Authorized approve/reject action |
| POST | `/api/v1/tasks` | Assign approved follow-up work |
| PATCH | `/api/v1/tasks/{id}` | Update task status |
| POST | `/api/v1/simulations/shipping` | Deterministic scenario calculation |
| POST | `/api/v1/copilot/query` | Tool-backed AI analysis |
| GET | `/api/v1/pipelines/runs` | Pipeline history |
| GET | `/api/v1/data-quality/violations` | Data quality incidents |
| POST | `/api/v1/pipelines/replay` | Authorized controlled replay |
| GET | `/health` | Application health |

The endpoints are proposed interfaces, not implemented or deployed APIs.

---

## 11. Technology stack

| Layer | Recommended MVP technology |
|---|---|
| Frontend | Next.js, React, TypeScript |
| UI | Tailwind CSS, shadcn/ui |
| Charts | Recharts |
| Backend | FastAPI, Pydantic |
| Ingestion and processing | Python, Pandas or Polars |
| Raw storage | Local Parquet; optional MinIO/S3 |
| Warehouse and serving database | PostgreSQL |
| SQL transformations | dbt Core |
| Orchestration | Apache Airflow |
| Validation and testing | pytest, dbt tests, explicit data contracts |
| ML | scikit-learn; optional XGBoost |
| Model tracking | MLflow or lightweight equivalent |
| AI | Tool-capable LLM API with structured outputs |
| RAG | Optional pgvector |
| Optimization | Optional OR-Tools, after constraints are available |
| Infrastructure | Docker Compose |
| CI/CD | GitHub Actions |
| Deployment | Local Docker demo first; optional Vercel frontend and container backend hosting |

A distributed platform is not necessary for the current dataset size. Databricks, PySpark, managed orchestration and cloud object storage can be introduced later as an enterprise-oriented variant. Verify hosting limits and pricing before selecting any paid infrastructure. The MVP should not require every optional technology.

---

## 12. Proposed repository structure

```text
SupplyChainIQ/
├── frontend/                 # Next.js application
├── backend/
│   ├── routers/
│   ├── services/
│   ├── models/
│   └── schemas/
├── data/                     # Local data; exclude sensitive/raw files from Git
│   ├── source/
│   ├── incoming/
│   ├── bronze/
│   ├── silver/
│   ├── quarantine/
│   └── ground_truth/
├── simulator/
│   ├── batch_generator.py
│   ├── anomaly_injector.py
│   ├── batch_releaser.py
│   └── event_replay.py
├── pipelines/
│   ├── ingestion/
│   ├── validation/
│   └── transformation/
├── dbt_project/
│   ├── models/
│   ├── macros/
│   └── tests/
├── orchestration/
│   └── dags/
├── ml/
│   ├── features/
│   ├── training/
│   ├── inference/
│   └── evaluation/
├── ai/
│   ├── tools/
│   ├── prompts/
│   ├── validators/
│   └── workflows/
├── optimization/
├── tests/
├── infrastructure/
├── docs/
├── .github/workflows/
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

Adapt the structure to the current repository instead of reorganizing existing working code unnecessarily.

---

## 13. Ten-week implementation roadmap

The roadmap assumes one developer and reuse of the existing simulator. Dates and milestones are planning targets, not commitments. Prioritize the P1 vertical slice before expanding into P2/P3 features.

| Week | Focus | Deliverables | Acceptance criteria |
|---|---|---|---|
| 1 | Requirements and source replay | Data profile, metric catalog, simulator review, order/outcome event separation | Deterministic replay; future outcomes unavailable at order creation |
| 2 | Bronze/Silver and data quality | Ingestion, validation, quarantine, metadata, recovery tests | Invalid records isolated; valid records preserved; retry does not duplicate records |
| 3 | Warehouse and dbt | Dimensional models, Gold KPIs, SQL tests | Distinct order counts and additive metrics reconcile with source |
| 4 | Orchestration and backend | Airflow DAG, FastAPI, database migrations, health and pipeline endpoints | Scheduled end-to-end processing runs without manual CSV upload |
| 5 | Executive and logistics UI | KPI dashboard, filtering, order list, shipping trends; risk baseline | UI matches published warehouse snapshot; baseline evaluated chronologically |
| 6 | ML inference and anomaly detection | Risk model evaluation, batch scoring, business alerts, pipeline UI | Predictions avoid leakage; injected spike detected without ground-truth access |
| 7 | Forecasting and commercial analytics | Demand baseline, optional access-log integration, sales/margin page, model tracking | Forecast backtest reported; retain clickstream only if useful and compatible |
| 8 | AI Decision Center | Typed analytical tools, incident reports, copilot, recommendation validation | AI numbers match source tools; unsupported causes are labeled hypotheses |
| 9 | Decisions and scenario simulation | Approval workflow, action tasks, audit history, shipping simulator | Authorized state transitions; scenario math tested; assumptions visible |
| 10 | Integration and deployment | Automated integration tests, Docker demo, documentation, portfolio demo | Clean setup reproduces the end-to-end incident and recovery workflows |

### 13.1 MVP release gate

- [ ] Source replay supports incremental orders and separate outcomes.
- [ ] Invalid records are quarantined with an auditable reason.
- [ ] Warehouse metrics reconcile to a validated reference.
- [ ] Scheduled pipeline executes and recovers from a simulated failure.
- [ ] Executive, logistics, AI decision and data operations pages are usable.
- [ ] Risk model is evaluated against a simple baseline; use baseline if stronger.
- [ ] Business anomaly detection catches the demonstration scenario.
- [ ] AI incident report uses verified evidence and passes validation.
- [ ] Manager can approve/reject a recommendation with an audit trail.
- [ ] Local demo setup is reproducible and private data is excluded.

If time is constrained, defer demand forecasting enhancements, the clickstream integration, scenario simulation and additional pages before compromising pipeline reliability or evidence quality.

### 13.2 Post-MVP backlog

- [ ] Expand demand forecasting to additional products and markets.
- [ ] Add forecast model monitoring and traffic-feature ablation studies.
- [ ] Add customer segmentation.
- [ ] Add policy/document RAG with citations.
- [ ] Introduce clearly marked synthetic inventory and supplier tables.
- [ ] Add replenishment and capacity planning scenarios.
- [ ] Deploy to cloud infrastructure with monitoring and budget controls.

---

## 14. Testing, evaluation and security

### 14.1 Testing strategy

| Test category | Coverage |
|---|---|
| Unit | Validation rules, parsing, KPI formulas, scenario calculations |
| Data contract | Required columns, types, unique keys, accepted values |
| Integration | Simulator → ingestion → warehouse → API |
| Replay/recovery | Duplicate batches, interrupted runs, checkpoints, schema drift |
| ML | Point-in-time features, chronological splits, baseline comparison, calibration |
| Anomaly detection | Clean replay and known injected incidents |
| AI | Structured response, evidence grounding, incorrect-number rejection, unavailable-data handling |
| API | Authentication, authorization, filtering, pagination, state transitions |
| Frontend | Core navigation, loading/error states, filter consistency |
| End-to-end | Automated incident-to-decision scenario |

### 14.2 Security and privacy

- Remove customer passwords, email addresses, street addresses and unnecessary personal identifiers from analytical and public demo data.
- Exclude or anonymize IP addresses; use pseudonymous customer identifiers only when necessary.
- Keep raw data and credentials out of Git; publish only permitted sanitized samples.
- Use environment variables or a secret manager for database and LLM credentials.
- Enforce read-only AI analytical access and role-based approval permissions.
- Validate API inputs, parameterize database queries and limit result sizes.
- Protect admin and replay endpoints; retain decision audit logs.
- Review original dataset licensing and redistribution conditions before publishing data.

### 14.3 Evaluation and limitations

Report observed outcomes, replay anomalies, predictive estimates and hypothetical scenarios as distinct classes. Publish actual test results and model metrics only after running the relevant evaluations. Do not claim real commercial cost reductions, production-scale performance or causal intervention effects based on this demonstration.

---

## 15. Portfolio demonstration

The main demo should tell one coherent business story instead of touring unrelated dashboards.

1. Start the environment and show a healthy data pipeline.
2. Release a simulated historical batch containing invalid records.
3. Show quarantined records and reconciled accepted data.
4. Release the shipping-delay anomaly scenario.
5. Show updated logistics KPIs and a detected incident.
6. Display risk-ranked open orders using the evaluated model or baseline.
7. Open the AI-generated incident report and inspect its evidence.
8. Run a hypothetical shipping improvement scenario.
9. Approve or reject an action and show its audit trail.
10. Replay a later batch, show refreshed performance and demonstrate failure recovery.

### 15.1 Portfolio deliverables

- GitHub repository with installation and reproducible demo instructions.
- Architecture diagram, warehouse schema and data dictionary mappings.
- Web application with representative screenshots or demo video.
- Pipeline and data quality documentation.
- Model evaluation and baseline comparison report.
- AI grounding and validation test results.
- API documentation and example requests.
- Decision scenario assumptions and limitations.

### 15.2 Skills demonstrated

| Role | Evidence |
|---|---|
| Data Engineer | Incremental ingestion, orchestration, quality, lineage and recovery |
| Analytics Engineer | SQL, dbt, dimensional modelling and KPI definitions |
| Data Analyst | Operational reporting, business investigations and recommendations |
| ML Engineer | Point-in-time features, baselines, evaluation and inference |
| AI Engineer | Tool calling, structured outputs, grounded recommendations and safeguards |
| Full-Stack Engineer | Frontend, APIs, persistence, state workflows and deployment |

---

## 16. Final product positioning

> SupplyChainIQ is an automated, AI-powered supply chain control tower that transforms raw transaction and browsing data into operational intelligence, predictive insights, evidence-based recommendations and human-reviewed business decisions.

The original datasets supply historical business activity. The simulator makes that activity arrive incrementally. The data pipeline makes it reliable and accessible. Machine learning provides predictive signals. AI converts verified evidence into recommendations. The web application enables people to investigate, decide, assign actions and evaluate subsequent performance.

**Recommended first vertical slice:** transaction replay → validation → Gold shipping KPIs → business anomaly detection → AI incident report → manager decision. Build this workflow end to end before expanding the product.

The compressed build schedule is `docs/10_Day_Build_Plan.md` for Days 1–10 and `docs/Day11_20_Build_Plan.md` for Days 11–20. Days 11–20 cover period comparison, a fitted risk model with registry and drift monitoring, sales and demand pages, decision evaluation, scenario math, LLM investigation with template fallback, RAG, and Docker or hosted startup.
