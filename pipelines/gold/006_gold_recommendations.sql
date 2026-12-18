-- Day 9.2 — One recommendation per stored business alert.
-- The same snapshot and scope does not insert a second row.
-- A later publish does not update the stored row.
-- This table does not change shipping outcomes, orders, or prices.
-- Fresh tables start with pending_review only.
-- 007_gold_decisions.sql extends status for approve, reject, and assign.

CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.ai_recommendations (
    recommendation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id bigint NOT NULL UNIQUE REFERENCES gold.business_alerts (alert_id),
    snapshot_at timestamptz NOT NULL,
    run_id bigint NOT NULL,
    scope text NOT NULL,
    metric text NOT NULL,
    title text NOT NULL,
    severity text NOT NULL,
    summary text NOT NULL,
    evidence jsonb NOT NULL,
    hypotheses jsonb NOT NULL,
    recommended_actions jsonb NOT NULL,
    assumptions jsonb NOT NULL,
    status text NOT NULL CHECK (status = 'pending_review'),
    requires_human_approval boolean NOT NULL CHECK (requires_human_approval),
    created_at timestamptz NOT NULL,
    UNIQUE (snapshot_at, scope)
);

CREATE INDEX IF NOT EXISTS gold_ai_recommendations_snapshot_idx
    ON gold.ai_recommendations (snapshot_at);
