# Day 2.4 — Anomaly profiles (delay spike)

> Full Day 2 write-up (all tasks + reasoning): [`../Day2_Build_Report.md`](../Day2_Build_Report.md)

Captured: `2026-12-14T08:48:13Z`  
Command: `./pipelines/replay/run_build_anomaly_profiles.sh --force`

## Profiles

| Profile | Path |
|---|---|
| clean | `data/batches/events/clean/` |
| anomaly_delay_spike | `data/batches/events/anomaly_delay_spike/` |

## Delay spike (shipping_outcome sequence 0006)

| Metric | Before | After |
|---|---:|---:|
| Late records (batch) | 582 | 682 |
| Late rate | 58.20% | 68.20% |
| Standard Class rows | 605 | 605 |
| Standard Class late | 244 | 344 |

- Target batch: `transactions_shipping_outcome_2015-02-02_0006`
- Release seq: `12`
- Flips: **100** (+100 late records, +10.00 pp)
- Clean checksum unchanged vs anomaly checksum differ: **True**

## Ground truth

Evaluation-only file (not for runtime detection features):

`data/batches/events/anomaly_delay_spike/ground_truth/delay_spike_outcome_0006.json`

## Artifacts

- Run log: `reports/day2/runs/day2_anomaly_profiles_run.txt`
- Summary JSON: `reports/day2/runs/day2_anomaly_profiles_summary.json`
- Profiles index: `data/batches/events/profiles.json`
