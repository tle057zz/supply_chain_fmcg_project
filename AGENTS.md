# SupplyChainIQ

- Use `SupplyChainIQ_Project_Plan.md` for product requirements, architecture, KPI definitions, implementation order, and release criteria.
- Prioritize the P1 vertical slice in the roadmap. The first milestone covers source profiling, the metric catalog, simulator review, and deterministic replay with separate order and outcome events.
- Keep source CSVs in `data/original/` unchanged. Keep private source data out of commits and demo artifacts. Use synthetic data for shareable fixtures.
- Keep future outcomes unavailable at order creation. Reconcile warehouse KPIs with validated source totals and verify retry behavior when changing ingestion or pipelines.
- Add setup and verification commands when the corresponding tooling is implemented.
- Source profiling: `./pipelines/profiling/run_profile.sh` refreshes `reports/source_profile.json`, `docs/Day1_Source_Profile.md`, and the profile section in `reports/01-project-introduction-and-data-source.html`.
- Bronze on Render: credentials in `pipelines/ingestion/.db_env` (gitignored). Load with `python3 pipelines/ingestion/load_bronze_render.py`; spot-check with `python3 pipelines/ingestion/check_bronze_render.py`. Expected counts: order_items 180,519; access_logs 469,977; data_dictionary 52. Re-running the loader must replace tables, not double rows.
- Day 3.1 idempotent batch Bronze ingest: `./pipelines/ingestion/run_ingest_bronze_batch.sh --batch-id <id>` or `--all` from `data/batches/incoming/clean/`. Ledger `bronze.ingest_batches`; payloads in `bronze.order_events` / `bronze.shipping_outcomes`. Same `batch_id` twice skips (no duplicates); `--replace` reloads.
- Day 3.2–3.3 Silver typing + validation: `./pipelines/silver/run_build_silver.sh --all` (or `--batch-id <id>`). Valid rows → `silver.order_events` / `silver.shipping_outcomes`; invalid → `silver.quarantine` with reason codes; ledger `silver.publish_batches`. Same batch+checksum skips; `--replace` rebuilds. Demo quarantine: `--replace --batch-id <order_batch> --inject-violations` (in-memory only; restore with `--replace` without inject).
- KPI catalog v0: `docs/Day1_KPI_Catalog_v0.md` (orders, units, net revenue via `Order Item Total`, profit, late shipping rate).
- Demo video: `python3 demo_video/build.py all` rebuilds `demo_video/output/SupplyChainIQ_demo.mp4`, its SRT captions, and the thumbnail from the script in `marketting.md`. Needs macOS `say`, ffmpeg, Pillow, and numpy. Preview frames with `python3 demo_video/build.py stills 5 60 --sheet`.
- Batch contract v0: `docs/Day1_Batch_Contract_v0.md` (`batch_id`, checksum, event vs ingestion time, order/outcome split rules).
- Reports hub (tabbed HTML): `reports/index.html`. Day progress: `reports/build_progress.html` (Days 1–3). Markdown: `reports/day1/Day1_Build_Report.md`, `reports/day2/Day2_Build_Report.md`, `reports/day3/Day3_Build_Report.md`. Run captures: `reports/day2/runs/`, `reports/day3/runs/`.
