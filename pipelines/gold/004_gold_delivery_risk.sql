-- Day 8.1 — Baseline late-shipping risk for orders with no outcome yet.
-- Scores are tied to gold.current_snapshot.snapshot_at.
-- The API reads these tables. It does not recompute the rate.

CREATE SCHEMA IF NOT EXISTS gold;

-- One row per Gold snapshot that has been scored.
CREATE TABLE IF NOT EXISTS gold.delivery_risk_publish (
    snapshot_at timestamptz PRIMARY KEY,
    model_version text NOT NULL,
    min_sample_size integer NOT NULL,
    threshold_rule text NOT NULL,
    threshold_rate numeric(12, 8) NOT NULL,
    scored_orders integer NOT NULL,
    above_threshold_orders integer NOT NULL
);

-- One row per eligible order in that snapshot.
-- Eligible: the order is in gold.fact_orders, has no gold.fact_shipping_outcomes row,
-- and order_status is not CANCELED.
-- Score: market × mode late rate when that slice has at least min_sample_size outcomes;
-- otherwise the shipping-mode late rate. Both rates come from published KPI slices.
CREATE TABLE IF NOT EXISTS gold.feature_delivery_risk (
    snapshot_at timestamptz NOT NULL,
    order_id bigint NOT NULL REFERENCES gold.fact_orders (order_id),
    market text,
    shipping_mode text NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    risk_score numeric(12, 8) NOT NULL,
    baseline_scope text NOT NULL,
    baseline_outcome_count bigint NOT NULL,
    baseline_late_count bigint NOT NULL,
    threshold_rate numeric(12, 8) NOT NULL,
    above_threshold boolean NOT NULL,
    model_version text NOT NULL,
    min_sample_size integer NOT NULL,
    threshold_rule text NOT NULL,
    PRIMARY KEY (snapshot_at, order_id)
);

CREATE INDEX IF NOT EXISTS gold_feature_delivery_risk_rank_idx
    ON gold.feature_delivery_risk (snapshot_at, risk_score DESC, revenue DESC, order_id);
