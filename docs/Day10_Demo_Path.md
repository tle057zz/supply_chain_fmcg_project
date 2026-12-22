# Day 10.3 — Scripted demo path

Release the delay-spike replay through sequence 12, confirm the stored alert and recommendation, then record a decision on `/decisions`.

The command does not release past the spike. The clean checkpoint stays unchanged. A failed tick leaves a pending batch; rerun the same command to finish that batch.

```bash
./orchestration/run_prepare_demo_replay.sh
SUPPLYCHAIN_API_TOKEN=demo-token ./orchestration/run_demo_path.sh
```

`run_demo_path.sh` ticks `anomaly_delay_spike` until sequence 12 (`transactions_shipping_outcome_2015-02-02_0006`), checks the warehouse for the overall and Standard Class alerts plus one recommendation per alert, and runs the Day 5 fail/recover proof on disposable Postgres. Pass `--skip-recovery` to skip that proof. Pass `--skip-api` to confirm the warehouse only.

Then open Decision Center, approve or reject one pending recommendation, and confirm the audit row on that card. Overview links each alert to its incident report and lists recommendations still waiting for review.

Quarantine beat, after the decision:

```bash
./orchestration/run_quarantine_beat.sh inject
# Open /operations and confirm the quarantined rows
./orchestration/run_quarantine_beat.sh restore
```

`inject` rebuilds Silver for `transactions_order_2015-01-30_0006` with in-memory violations. Bronze is unchanged. Gold is not rebuilt. `restore` republishes that batch without the injected rows.

The click path is `docs/Day10_Demo_Script.md`. Architecture notes are `docs/Day10_Architecture.md`. The Day 10 proof is `reports/day10/Day10_Build_Report.md`.

```bash
# API confirm uses the same token as the web app
# Recovery proof needs local initdb / pg_ctl
python3 -m orchestration.demo_path --skip-recovery
```
