# Day 10 — Demo script

Short path for the delay-spike demo. The warehouse should already be at sequence 12. Do not release sequence 13 during this script.

Setup and the scripted release are in `docs/Day10_Local_Startup.md` and `docs/Day10_Demo_Path.md`. Architecture notes are in `docs/Day10_Architecture.md`.

## 1. Start

```bash
./scripts/start_local.sh --check
./scripts/start_local.sh
```

Open http://127.0.0.1:3001. The header time is `gold.current_snapshot.snapshot_at`.

If the replay is still before the spike:

```bash
./orchestration/run_prepare_demo_replay.sh
SUPPLYCHAIN_API_TOKEN=demo-token ./orchestration/run_demo_path.sh
```

That command stops at sequence 12, `transactions_shipping_outcome_2015-02-02_0006`.

## 2. Overview

On Executive Overview, confirm the published cards, then the two stored alerts:

- Overall late shipping rate
- Standard Class late shipping rate

Open **Incident report** on the overall alert. The rates on that page are copied from the stored alert. Backlog and capacity are labeled Hypothesis.

The Recommendations section lists rows still `pending_review`. After both spike recommendations are decided, that section shows 0 pending.

## 3. Decision

Open Decision Center. Each card links to the same incident report.

If a recommendation is still pending, approve or reject it with a reviewer and a rationale, then confirm the audit row. An approved row can be assigned. A decision does not change shipping, orders, or prices.

Ask the snapshot: “What are the published orders, revenue, profit, and late shipping rate?” The answer is a template. Every number must match the KPI tool.

## 4. Quarantine beat

```bash
./orchestration/run_quarantine_beat.sh inject
```

Open Data Operations. Quarantined should be 5 for `transactions_order_2015-01-30_0006`. The published KPI cards stay on the same snapshot.

```bash
./orchestration/run_quarantine_beat.sh restore
```

Reload Data Operations. Quarantined should be 0. Accepted should be 12,000.

## 5. Stop

Ctrl+C in the startup terminal stops the API and the web app.
