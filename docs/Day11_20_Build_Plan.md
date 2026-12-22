# SupplyChainIQ — Day 11–20 Build Plan

**Goal:** Extend the Day 10 incident-to-decision demo with the pages, models, and hosting that the 10-day slice deferred.

Days 1–10 delivered the P1 vertical slice: replay → quarantine → Gold KPIs → late-rate alert → template recommendation → human decision. This plan adds the remaining product surfaces and the stronger decision-support path. It aligns with `SupplyChainIQ_Project_Plan.md`. Days 1–10 stay in `docs/10_Day_Build_Plan.md`.

```text
Day 10 demo
  → period comparison
  → fitted risk model, registry, drift
  → sales page + demand forecast
  → close / evaluate a decision
  → scenario math
  → LLM investigation with template fallback
  → RAG over approved documents
  → Docker demo and hosted app
```

Start from the Day 10 warehouse and app. Do not rebuild Days 1–10.

---

## Day 11 — Period comparison

- Publish period-over-period KPI changes for the current snapshot versus an earlier published snapshot or a documented date window
- Show those changes on Executive Overview
- Add the read-only copilot tool `compare_periods`
- Keep every displayed number tied to Gold, with grain and snapshot labeled

**Done when:** Overview and the copilot can show a verified change versus the prior period, and a missing prior period is refused rather than invented.

---

## Day 12 — Fitted late-shipping risk model

- Build point-in-time features that are available at order creation
- Train and evaluate a candidate model on a chronological split
- Compare it with the current market × mode / shipping-mode baseline
- Promote the candidate only if it beats the baseline on the documented metrics
- Keep leakage fields out of scoring: actual shipping days, delivery status, `Late_delivery_risk`

**Done when:** Open orders are scored by the promoted model or the retained baseline, and the evaluation report records both results.

---

## Day 13 — Model registry and drift

- Record model version, training window, features, metrics, and artifact path
- Show model version and scoring timestamp on Order & Logistics
- Monitor realized late outcomes against the scores that were published earlier
- Surface drift or performance drop on Data Operations
- Do not silently replace the active model

**Done when:** A scored snapshot can be traced to one registered version, and a later outcome batch can update the monitoring view.

---

## Day 14 — Sales and profitability

- Publish Gold sales tables: revenue, profit, margin, discount, and order value by product, category, and market
- Add the Sales & Profitability page
- Reconcile sales totals to the same snapshot KPIs used on Overview
- Label historical associations; do not claim a discount caused a profit change

**Done when:** The sales page matches reconciled Gold totals for the published snapshot.

---

## Day 15 — Demand forecasting

- Build daily and weekly units ordered by product and category from released orders only
- Start with seasonal-naive and moving-average baselines
- Forecast 7, 14, and 30 days, with a category fallback for sparse products
- Backtest with rolling origin; report MAE, WAPE, and bias
- Add the Demand Intelligence page and the read-only tool `get_demand_forecast`
- Treat recorded orders as a demand proxy; stockouts are not in the source

**Done when:** The demand page shows a backtested baseline forecast for the current replay window, and the copilot can retrieve that forecast without inventing numbers.

---

## Day 16 — Close and evaluate a decision

- Extend the lifecycle: `ASSIGNED → COMPLETED → EVALUATED`
- Let a reviewer close an assigned task and record an evaluation note
- Store before/after metrics from published snapshots; do not claim the action caused the change
- Keep the audit history after later batches

**Done when:** An approved recommendation can be assigned, completed, and evaluated, and Decision Center shows that history.

---

## Day 17 — Scenario math

- Add one transparent shipping scenario with explicit cost and capacity assumptions
- Compute the scenario in SQL or Python; the UI and copilot only display that result
- Add the read-only tool `simulate_scenario`
- Keep scenario output labeled as a simulation, separate from observed KPIs

**Done when:** A manager can run the documented scenario, see the assumptions and the calculated result, and the copilot returns the same figures.

---

## Day 18 — LLM investigation

- Send verified alert, KPI, risk, and recommendation evidence to an LLM
- Require structured output for the incident report and recommendation
- Validate every number against the tool payload; withhold a mismatch and fall back to the current template
- Keep hypotheses labeled; the LLM does not approve, assign, or change shipping, orders, or prices
- Record model version, prompt version, evidence, and latency
- Keep API keys in gitignored env files

**Done when:** A spike alert can produce an LLM report whose numbers match the stored evidence, and a failed or invalid LLM response falls back to the template.

---

## Day 19 — RAG and remaining copilot tools

- Index the data dictionary, approved policy notes, and stored incident reports
- Retrieve citations with answers; treat retrieved text as untrusted input
- Add `generate_report` for a management brief assembled from verified tools
- Keep forecast, scenario, and period tools on the same number-check rule
- Refuse a question when the retrieved documents do not support the claim

**Done when:** A copilot answer can cite an approved document or a stored incident, and an unsupported claim is refused.

---

## Day 20 — Packaging and hosting

- Add Docker Compose for the API and web app, still using the existing warehouse connection
- Publish replay checkpoint and run history where a hosted API can read them
- Host the API and web app; keep credentials and private source data out of the image and the repo
- Keep one-command local startup working
- Optional platform work after the Docker demo runs: dbt models for Gold, an Airflow DAG around `run_once`, Databricks as an enterprise variant
- Write a Day 20 demo script, architecture notes, and run capture

**Done when:** A clean machine can start the stack, open the hosted or composed app, and walk the Day 10 incident path plus the Day 11–19 pages that were completed.

---

## Daily non-negotiables

- Keep `data/original/` unchanged
- No future outcomes at order creation or at scoring time
- Reconcile warehouse KPIs after pipeline changes
- Keep LLM and scenario numbers tied to verified tool results
- Prefer a working page over an unused platform migration
- Do not commit credentials, `.db_env`, or `frontend/.env.local`

---

## Still later than Day 20

| Later | Why |
|---|---|
| Customer segmentation | P3; not required for the control-tower demo |
| Synthetic inventory and supplier tables | Source does not contain them |
| Replenishment optimization | Needs inventory inputs the dataset does not have |
| Clickstream demand features | Add only if coverage and mapping are proven useful |

---

## Checkpoints

| Day | Checkpoint |
|---|---|
| 11 | Overview shows a verified period change |
| 13 | Risk scores are evaluated, registered, and monitored |
| 15 | Sales and demand pages match published Gold |
| 17 | A decision can be evaluated, and one scenario can be calculated |
| 19 | LLM and RAG answers stay grounded, with template fallback |
| 20 | Composed or hosted demo reproduces the incident-to-decision path |
