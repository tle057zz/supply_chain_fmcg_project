-- Day 4.4 — Canonical Gold snapshot for UI / API freshness.
-- Contract: docs/Day4_Snapshot_Contract_v0.md
-- One logical publish: publish_runs.snapshot_at == kpi_totals.snapshot_at
--                     == all kpi_by_market_mode.snapshot_at rows.

CREATE SCHEMA IF NOT EXISTS gold;

-- Single-row (when Gold is published) freshness + KPI payload for serving.
CREATE OR REPLACE VIEW gold.current_snapshot AS
SELECT
    pr.run_id,
    pr.snapshot_at,
    pr.built_at,
    pr.silver_fingerprint,
    pr.notes AS publish_notes,
    kt.orders,
    kt.units,
    kt.revenue,
    kt.profit,
    kt.outcome_count,
    kt.late_count,
    kt.late_shipping_rate,
    (
        SELECT count(*)::bigint
        FROM gold.kpi_by_market_mode m
        WHERE m.snapshot_at = kt.snapshot_at
    ) AS market_mode_slices
FROM gold.publish_runs pr
JOIN gold.kpi_totals kt
  ON kt.silver_fingerprint = pr.silver_fingerprint
 AND kt.snapshot_at = pr.snapshot_at
WHERE pr.snapshot_at = (SELECT max(snapshot_at) FROM gold.publish_runs);
