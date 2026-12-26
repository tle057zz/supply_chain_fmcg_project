# SupplyChainIQ — reports

**Start here (browser, tabbed pages):**

```bash
open reports/index.html
```

| Page | What it is |
|---|---|
| [`index.html`](index.html) | Hub |
| [`01-project-introduction-and-data-source.html`](01-project-introduction-and-data-source.html) | Project intro + source (tabbed) |
| [`build_progress.html`](build_progress.html) | Day 1–10 results & reasoning (tabbed) |

## Layout

```text
reports/
  index.html
  01-project-introduction-and-data-source.html   # profiler updates PROFILE_* block
  build_progress.html
  assets/report.css
  assets/tabs.js
  source_profile.json                            # profiler output (path fixed)
  day1/Day1_Build_Report.md
  day2/Day2_Build_Report.md
  day2/runs/                                     # captured logs / JSON / short notes
  day3/Day3_Build_Report.md
  day3/runs/                                     # Day 3 captured logs / JSON / short notes
  day4/Day4_Build_Report.md
  day4/runs/                                     # Day 4 captured logs / JSON / short notes
  day5/Day5_Build_Report.md
  day5/runs/                                     # Day 5 proof captures
  day6/Day6_Build_Report.md
  day6/runs/                                     # Day 6 snapshot check
  day7/Day7_Build_Report.md
  day7/runs/                                     # Day 7 snapshot refresh
  day8/Day8_Build_Report.md
  day8/runs/                                     # Day 8 snapshot check
  day9/Day9_Build_Report.md
  day9/runs/                                     # Day 9 snapshot check
  day10/Day10_Build_Report.md
  day10/runs/                                    # Day 10 proof captures
  day10/screens/                                 # Day 10 web app screenshots
  assets/orchestration-layer.svg
```

## Markdown archives

| Day | File |
|---|---|
| 1 | [`day1/Day1_Build_Report.md`](day1/Day1_Build_Report.md) |
| 2 | [`day2/Day2_Build_Report.md`](day2/Day2_Build_Report.md) |
| 3 | [`day3/Day3_Build_Report.md`](day3/Day3_Build_Report.md) |
| 4 | [`day4/Day4_Build_Report.md`](day4/Day4_Build_Report.md) |
| 5 | [`day5/Day5_Build_Report.md`](day5/Day5_Build_Report.md) |
| 6 | [`day6/Day6_Build_Report.md`](day6/Day6_Build_Report.md) |
| 7 | [`day7/Day7_Build_Report.md`](day7/Day7_Build_Report.md) |
| 8 | [`day8/Day8_Build_Report.md`](day8/Day8_Build_Report.md) |
| 9 | [`day9/Day9_Build_Report.md`](day9/Day9_Build_Report.md) |
| 10 | [`day10/Day10_Build_Report.md`](day10/Day10_Build_Report.md) |

## Day 2 run captures

| Task | Folder files |
|---|---|
| 2.2 Order/outcome | `day2/runs/day2_order_outcome_split_*` |
| 2.3 Checkpoint | `day2/runs/day2_checkpoint_watermark_*` |
| 2.4 Anomaly | `day2/runs/day2_anomaly_profiles_*` |

## Day 3 run captures

| Task | Folder files |
|---|---|
| 3.1 Idempotent Bronze ingest | `day3/runs/day3_bronze_batch_ingest_*` |
| 3.2 Silver typing | `day3/runs/day3_silver_typing_*` |
| 3.3 Validation + quarantine | `day3/runs/day3_quarantine_*` |
| 3.4 Retry no duplicates | `day3/runs/day3_retry_idempotency_*` |

## Day 4 run captures

| Task | Folder files |
|---|---|
| 4.1 Dims/facts | `day4/runs/day4_dims_facts_*` |
| 4.2 Gold KPIs | `day4/runs/day4_kpis_*` |
| 4.3 Reconcile | `day4/runs/day4_reconcile_*` |
| 4.4 Snapshot freshness | `day4/runs/day4_snapshot_*` |

## Day 5 run captures

| Task | Folder files |
|---|---|
| 5.4 Unattended proof | `day5/runs/day5_proof_*` |

## Day 6 run captures

| Task | Folder files |
|---|---|
| 6.8 Snapshot proof | `day6/runs/day6_snapshot_check.json` |

## Day 7 run captures

| Task | Folder files |
|---|---|
| Snapshot refresh | `day7/runs/day7_snapshot_refresh.json` |

## Day 8 run captures

| Task | Folder files |
|---|---|
| Snapshot check | `day8/runs/day8_snapshot_check.json` |

## Day 9 run captures

| Task | Folder files |
|---|---|
| Snapshot check | `day9/runs/day9_snapshot_check.json` |

## Day 10 run captures

| Task | Folder files |
|---|---|
| Integration proof | `day10/runs/day10_proof_summary.json` |
| Reconcile | `day10/runs/day10_reconcile.json` |
| Demo path | `day10/runs/day10_demo_path_*` |
| Decisions | `day10/runs/day10_decisions.json` |
| UI check | `day10/runs/day10_ui_check.json` |
| Quarantine beat | `day10/runs/day10_quarantine_*` |

## Architecture diagrams

| Diagram | File | Where shown |
|---|---|---|
| Bronze → Silver | [`assets/bronze-silver-layer.svg`](assets/bronze-silver-layer.svg) | Day 3 overview in `build_progress.html` |
| Silver → Gold | [`assets/gold-layer.svg`](assets/gold-layer.svg) | Day 4 overview in `build_progress.html` |
| Orchestration | [`assets/orchestration-layer.svg`](assets/orchestration-layer.svg) | Day 5 overview in `build_progress.html` |

## Related docs (outside this folder)

- `docs/10_Day_Build_Plan.md`
- `docs/Day11_20_Build_Plan.md`
- `docs/Day1_Source_Profile.md`
- `docs/Day1_KPI_Catalog_v0.md`
- `docs/Day1_Batch_Contract_v0.md`
- `docs/Day4_Snapshot_Contract_v0.md`
- `docs/Day5_Run_Once.md`
- `docs/Day6_API.md`

## Do not move

- `source_profile.json` — written by `pipelines/profiling/profile_sources.py`
- `01-project-introduction-and-data-source.html` — same script refreshes the `<!-- PROFILE_START -->` … `<!-- PROFILE_END -->` block
