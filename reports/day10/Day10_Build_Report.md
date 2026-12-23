# Day 10 — Integration demo hardening (detailed report)

> **Prefer tabs?** Open [`../build_progress.html`](../build_progress.html) (Day 10 tab).

**Status:** Complete  
**Plan:** `docs/10_Day_Build_Plan.md` · Day 10  
**Done when:** schedule batch → alert → recommendation → decision.

The demo replay is `anomaly_delay_spike`. Sequence 12 is `transactions_shipping_outcome_2015-02-02_0006`. The clean checkpoint stays at sequence 7. Decision support on this slice is a stored alert, a template report, a template recommendation, and a human decision.

Demo script: [`docs/Day10_Demo_Script.md`](../../docs/Day10_Demo_Script.md).  
Architecture notes: [`docs/Day10_Architecture.md`](../../docs/Day10_Architecture.md).

---

## 1. Goal

Harden the vertical slice into one demo a person can start, watch, and decide.

```text
start local
  → replay through the delay spike
  → alert + template recommendation
  → incident report
  → approve or reject
  → quarantine beat, then restore
```

Day 10 also covers one-command startup, retry/recovery, and these notes. Databricks, hosted Render app, forecasting, RAG, and scenario math stay deferred.

---

## 2. What we achieved

| Plan item | Met? | Result |
|---|---|---|
| End-to-end scripted demo path | Yes | `./orchestration/run_demo_path.sh` stops at sequence 12 and confirms both spike alerts and one recommendation per alert |
| One-command local startup | Yes | `./scripts/start_local.sh` starts the API on 8001 and the web app on 3001 |
| Reconciliation / retry gaps | Yes | Gold reconcile passed 3/3. The Day 5 fail/recover proof passed on disposable Postgres |
| Incident on screen through the decision | Yes | Overview and Decision Center link to `/alerts/{alert_id}`. Stored alerts and decisions stay after later work |
| Short demo script + architecture notes | Yes | `docs/Day10_Demo_Script.md`, `docs/Day10_Architecture.md` |

The 19 December 2026 proof left the live warehouse on the spike snapshot. Both recommendations were already decided, so the proof re-read those audit rows. It did not record a second decision.

---

## 3. How to run

```bash
./scripts/start_local.sh --check
./scripts/start_local.sh
./orchestration/run_prepare_demo_replay.sh
SUPPLYCHAIN_API_TOKEN=demo-token ./orchestration/run_demo_path.sh
```

Then follow the demo script. Startup details: `docs/Day10_Local_Startup.md`. Release details: `docs/Day10_Demo_Path.md`.

---

## 4. Integration proof

Checked at 2026-12-19 12:37–12:41 UTC against the live Render warehouse and the local app.

### Startup and reconcile

`./scripts/start_local.sh --check` returned `check=ok`.

`./pipelines/gold/run_reconcile_gold.sh --scope all` passed pipeline, catalog, and freshness. Gold matched Silver: 2,012 orders, 13,291 units, revenue 1,062,259.99, profit 129,886.07, 6,000 outcomes, 3,315 late, late rate 0.5525. Catalog still matched the Day 1 Bronze seed of 180,519 rows. Freshness used one `snapshot_at`: `2026-12-19T06:01:55.752816Z`, run 11.

Capture: `reports/day10/runs/day10_reconcile.json`.

### Demo path

The warehouse was already at sequence 12, so the scripted path took **0 ticks**. It confirmed:

| Check | Result |
|---|---|
| Last batch | `transactions_shipping_outcome_2015-02-02_0006` |
| Alert 15 | overall, observed 0.682, baseline 0.5266 |
| Alert 16 | Standard Class, observed 0.56859504, baseline 0.359447 |
| Recommendation 23 | approved |
| Recommendation 24 | rejected |
| Clean checkpoint | unchanged at sequence 7 |
| Recovery proof | PASS on disposable Postgres |

The recovery proof forces a Silver failure, then the next tick finishes the same batch. That traceback is expected. The live demo tick was not failed.

Captures: `reports/day10/runs/day10_demo_path_summary.json`, `reports/day10/runs/day10_demo_path_run.txt`. The recovery run also refreshed `reports/day5/runs/`.

### Decision audit

| Recommendation | Decision |
|---|---|
| 23, overall | demo-reviewer approved. “Approve the overall late-shipping review for the spike batch.” |
| 24, Standard Class | Lee rejected. “No clue.” |

Neither row has a follow-up task. Capture: `reports/day10/runs/day10_decisions.json`.

### Screens

| Screen | Result |
|---|---|
| Overview | 2 stored alerts, incident links, 0 pending, cards 2,012 / $1,062,259.99 / 55.3%, run 11 |
| `/alerts/15` | Overall incident. Hypotheses labeled Hypothesis |
| Decision Center | Approved and rejected cards, both audit rows, incident links |
| Copilot | Template KPI answer. 7 numbers matched `get_business_kpis` |
| Operations after restore | Sequence 12, accepted 12,000, quarantined 0 |

Capture: `reports/day10/runs/day10_ui_check.json`.

### Quarantine beat

`inject` rebuilt Silver for `transactions_order_2015-01-30_0006` with in-memory violations. Bronze stayed unchanged. Gold was not rebuilt.

| | Inject | Restore |
|---|---:|---:|
| Accepted | 11,995 | 12,000 |
| Quarantined | 5 | 0 |
| Snapshot | `2026-12-19T06:01:55.752816Z` | same |
| KPI orders / revenue / late rate | 2,012 / 1,062,259.99 / 0.5525 | same |

The five reason codes were `missing_order_id`, `missing_order_item_id`, `negative_quantity`, `missing_or_invalid_order_date`, and `duplicate_order_item_id_in_batch`. After restore, Silver order metrics matched Gold again.

Captures: `reports/day10/runs/day10_quarantine_inject.json`, `reports/day10/runs/day10_quarantine_restore.json`.

### Unit tests

```bash
python3 -m unittest tests.test_demo_path tests.test_demo_replay tests.test_start_local tests.test_incident_report tests.test_recommendations tests.test_decisions tests.test_copilot tests.test_delay_anomaly tests.test_schedule tests.test_run_once
```

43 tests, OK, 1 skipped.

---

## 5. Demo path through the product

1. Start the API and web app.
2. Release through sequence 12 if the checkpoint is earlier.
3. On Overview, open the overall incident report.
4. On Decision Center, read the stored recommendation and the audit row. Approve or reject only if a row is still pending.
5. Inject quarantine, confirm Operations, restore.

The published snapshot for this proof:

| KPI | Value |
|---|---:|
| Orders | 2,012 |
| Units | 13,291 |
| Revenue | 1,062,259.99 |
| Profit | 129,886.07 |
| Outcomes / late | 6,000 / 3,315 |
| Late rate | 55.3% |

---

## 6. Architecture

The scheduler releases one batch. Bronze stores the payload. Silver types valid rows and quarantines invalid ones. Gold publishes facts, KPIs, and one `snapshot_at`. Reconcile checks Gold against Silver. The detector stores a late-rate alert. The recommendation copies the incident report and waits for a person.

Order creation cannot see the later shipping outcome. The demo window is LATAM, sequences 1–12. Full history is 362 steps and is not required for this demo.

The incident report, recommendation, and copilot are templates. Risk scores are historical late rates. There is no trained predictor and no language model in this slice.

More detail: `docs/Day10_Architecture.md`.

---

## 7. Artifacts

| Kind | Path |
|---|---|
| Markdown report | `reports/day10/Day10_Build_Report.md` |
| Proof summary | `reports/day10/runs/day10_proof_summary.json` |
| Demo script | `docs/Day10_Demo_Script.md` |
| Architecture notes | `docs/Day10_Architecture.md` |
| Demo path | `docs/Day10_Demo_Path.md` |
| Local startup | `docs/Day10_Local_Startup.md` |
| Startup command | `scripts/start_local.sh` |
| Scripted release | `orchestration/run_demo_path.sh` |
| Quarantine beat | `orchestration/run_quarantine_beat.sh` |

The tabbed progress page covers Days 1–10, including this demo proof. The Day 9 markdown report is `reports/day9/Day9_Build_Report.md`.

---

## 8. Day 10 complete

The demo can start locally, show the spike incident, keep the decision on screen, and restore quarantine. Later work, outside this 10-day slice: a trained risk model, a language-model investigator, forecasting, and hosting.
