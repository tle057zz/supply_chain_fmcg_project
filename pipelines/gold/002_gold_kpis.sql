-- Day 4.2 — Gold KPI publish (catalog v0).
-- Grain: overall totals + market × shipping_mode slices.
-- Formulas: docs/Day1_KPI_Catalog_v0.md

CREATE SCHEMA IF NOT EXISTS gold;

-- One row for the current Gold snapshot (totals).
CREATE TABLE IF NOT EXISTS gold.kpi_totals (
    snapshot_at timestamptz PRIMARY KEY,
    silver_fingerprint text NOT NULL,
    orders bigint NOT NULL,
    units bigint NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    outcome_count bigint NOT NULL,
    late_count bigint NOT NULL,
    late_shipping_rate numeric(12, 8) NOT NULL
);

-- One row per market × shipping_mode.
CREATE TABLE IF NOT EXISTS gold.kpi_by_market_mode (
    market text NOT NULL,
    shipping_mode text NOT NULL,
    snapshot_at timestamptz NOT NULL,
    orders bigint NOT NULL,
    units bigint NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    outcome_count bigint NOT NULL,
    late_count bigint NOT NULL,
    late_shipping_rate numeric(12, 8),
    PRIMARY KEY (market, shipping_mode)
);

CREATE INDEX IF NOT EXISTS gold_kpi_by_market_mode_mode_idx
    ON gold.kpi_by_market_mode (shipping_mode);

CREATE INDEX IF NOT EXISTS gold_kpi_by_market_mode_snap_idx
    ON gold.kpi_by_market_mode (snapshot_at);
