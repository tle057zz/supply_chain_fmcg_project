# Day 10 — Architecture notes

SupplyChainIQ is a batch control tower for a simulated order history. A scheduler releases one batch, the warehouse publishes Gold, and the web app reads that snapshot. Decision support uses stored evidence, templates, and a human decision.

## Flow

```text
release schedule
  → Bronze batch ingest
  → Silver typing + quarantine
  → Gold dims, facts, KPIs, snapshot
  → reconcile
  → late-rate alert
  → template recommendation
  → web app + human decision
```

`python3 -m orchestration.run_once` runs that path for one batch. A pending marker is written before release. The next invocation finishes that batch and does not release the following one.

## Replay

History is split into chronological batches of about 1,000 rows. Order events and shipping outcomes are separate. An order batch does not carry that order’s later shipment result.

Two profiles exist:

| Profile | Role |
|---|---|
| `clean` | Baseline replay. The Day 10 demo leaves this checkpoint at sequence 7. |
| `anomaly_delay_spike` | Demo replay. Sequence 12 is `transactions_shipping_outcome_2015-02-02_0006`. |

The demo path stops at sequence 12. Later batches stay unreleased.

## Warehouse

| Layer | What it holds |
|---|---|
| Bronze | Accepted batch payloads and the ingest ledger |
| Silver | Typed rows. Invalid rows go to `silver.quarantine` with reason codes |
| Gold | Dims, facts, KPI tables, `gold.current_snapshot` |

The API and the web app read published Gold, quarantine, and run history. They do not recompute the catalog totals. One `snapshot_at` is the freshness time on every screen.

Source CSVs in `data/original/` stay unchanged. Credentials stay in gitignored env files.

## Signals and decision support

Late-shipping risk is a baseline rate: the market × mode late rate when that slice has at least 30 outcomes, otherwise the shipping-mode rate. High risk means the score is above the snapshot late rate.

An alert is stored when the latest outcome batch is more than 15 percentage points above earlier outcome batches, for the overall rate and for Standard Class. The same metric, scope, and batch inserts once. A later snapshot keeps the stored alert.

The incident report, the recommendation, and the copilot answer are templates. They copy stored rates. They do not call a language model. Hypotheses are labeled. The copilot routes one question to one read-only tool and withholds any number that does not match that tool payload.

A recommendation stays `pending_review` until a person approves or rejects it. Approval can create one follow-up task. None of those actions change shipping, orders, or prices.

## Local demo

`./scripts/start_local.sh` starts the API on port 8001 and the web app on port 3001. The scheduler is a separate command. The recovery proof uses disposable local Postgres and synthetic batches. It does not fail a live demo tick.
