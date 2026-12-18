-- Day 8.2 — Business alerts for a late-shipping jump.
-- Valid late rows stay in gold.fact_shipping_outcomes. This table is not quarantine.
-- One row per snapshot, metric, and scope. Detecting the same snapshot again
-- does not insert a second row.

CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.business_alerts (
    alert_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_at timestamptz NOT NULL,
    detected_at timestamptz NOT NULL,
    metric text NOT NULL,
    scope text NOT NULL,
    baseline_rate numeric(12, 8) NOT NULL,
    observed_rate numeric(12, 8) NOT NULL,
    baseline_outcome_count bigint NOT NULL,
    observed_outcome_count bigint NOT NULL,
    baseline_late_count bigint NOT NULL,
    observed_late_count bigint NOT NULL,
    severity text NOT NULL,
    batch_id text NOT NULL,
    threshold_rule text NOT NULL,
    min_sample_size integer NOT NULL,
    UNIQUE (snapshot_at, metric, scope)
);

CREATE INDEX IF NOT EXISTS gold_business_alerts_snapshot_idx
    ON gold.business_alerts (snapshot_at);
