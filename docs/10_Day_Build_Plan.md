# SupplyChainIQ — 10-Day Build Plan

**Goal:** Demo a web app backed by a scheduled batch pipeline.

```text
Replay next batch on schedule
  → validate / quarantine
  → refresh Gold shipping KPIs
  → detect anomaly / risk
  → show in web app
  → manager approves/rejects recommendation
```

Aligns with `SupplyChainIQ_Project_Plan.md` and prioritizes the P1 vertical slice.

---

## Day 1 — Source + Bronze baseline

- Profile 3 CSVs (counts, dates, keys, PII notes)
- Confirm Postgres Bronze load is reproducible
- Draft KPI catalog v0 (orders, revenue, profit, units, late rate)
- Define batch contract: `batch_id`, checksum, event/ingestion time

**Done when:** Bronze tables match source counts; KPI list written.

---

## Day 2 — Batch replay design

- Split history into chronological batches (~1k rows)
- Separate **order events** from **shipping outcomes**
- Add checkpoint / watermark so replay is restartable
- Build clean + anomaly profiles (at least one delay-spike batch)

**Done when:** You can release batch N, then N+1, without future leakage at order time.

---

## Day 3 — Ingestion + data quality

- Bronze ingest per batch (idempotent)
- Silver typing/standardization
- Validation rules + quarantine table
- Retry test: same batch twice does not duplicate

**Done when:** Bad rows quarantined; good rows land once; counts reconcile.

---

## Day 4 — Gold warehouse

- Dim/fact basics (order, product, date, shipping)
- Gold KPIs: distinct orders, revenue, profit, late rate by market/mode
- Reconcile Gold totals vs validated Silver/source
- Snapshot timestamp for UI freshness

**Done when:** KPI numbers match reference queries.

---

## Day 5 — Orchestration schedule

- Manual job: release → ingest → validate → Gold → reconcile ([run-once setup and verification](Day5_Run_Once.md))
- Auto-recover pending batch before releasing the next (same command; lock blocks overlap)
- Schedule: `./orchestration/run_schedule.sh` (interval + optional `--ticks`)
- Durable run history: `<events-dir>/run_history.jsonl` (batch, stages, snapshot_at, errors)
- Controlled replay / proof: `./orchestration/run_prove_day5.sh` (two ticks + fail/recover)

**Done when:** Timer alone advances watermark and refreshes KPIs. *(Met — see `reports/day5/`.)*

---

## Day 6 — Backend API

- FastAPI: health, KPIs, orders, pipeline runs, quality violations
- Filters + pagination + snapshot timestamp
- Auth stub good enough for demo
- Seed serving tables from Gold

**Done when:** UI can be built against stable endpoints.

---

## Day 7 — Web app P1 screens (part 1)

- Executive Overview (KPI cards, trends, filters, freshness)
- Order & Logistics (search/filter, late trends, risk placeholder)
- Shared layout/nav

**Done when:** App reflects live Gold snapshot after a batch run.

---

## Day 8 — Risk + anomaly + Data Ops UI

- Baseline late-shipping risk scoring on eligible open orders
- Business anomaly detection on demo spike batch
- Data Operations page: runs, accepted/rejected, quarantine, replay

**Done when:** Injected delay batch creates a visible alert.

---

## Day 9 — AI Decision Center

- Incident report from verified KPIs + anomaly evidence
- Recommendation with assumptions + approve/reject/assign
- Simple copilot tools that only read trusted APIs/SQL
- Validate AI numbers against source tools

**Done when:** Manager can approve/reject with audit trail.

---

## Day 10 — Integration demo hardening

- End-to-end scripted demo path
- One-command local startup (compose if needed)
- Fix reconciliation / retry gaps
- Short demo script + architecture notes
- Defer: Databricks, Render, deep forecasting, full sales page

**Done when:** Clean run: schedule batch → alert → recommendation → decision.

Days 11–20 continue from this slice: `docs/Day11_20_Build_Plan.md`.

---

## Daily non-negotiables

- Keep `data/original/` unchanged
- No future outcomes at order creation
- Reconcile warehouse KPIs after pipeline changes
- Prefer working vertical slice over extra pages

---

## Explicitly out of 10 days

These items move to Days 11–20 in `docs/Day11_20_Build_Plan.md`, except inventory optimization.

| Later | Where |
|---|---|
| Period comparison | Day 11 |
| Fitted risk model, registry, drift | Days 12–13 |
| Sales page and demand forecasting | Days 14–15 |
| Close / evaluate a decision | Day 16 |
| Scenario math | Day 17 |
| LLM investigation and RAG | Days 18–19 |
| Docker Compose, hosted app and API | Day 20 |
| dbt, Airflow, Databricks | Day 20 optional, after the Docker demo |
| Inventory / optimization | Still later; dataset insufficient |

---

## Checkpoints

| Day | Checkpoint |
|---|---|
| 3 | Batches ingest cleanly with quarantine |
| 5 | Schedule moves data without manual CSV upload |
| 7 | Web app shows post-batch KPI refresh |
| 10 | Full incident-to-decision demo |
| 20 | Days 11–20 plan: `docs/Day11_20_Build_Plan.md` |
