-- Day 3.3 — Quarantine + publish ledger counters for validation.
-- Invalid rows land here with reason codes; valid rows stay in silver.* event tables.

CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.quarantine (
    quarantine_id bigserial PRIMARY KEY,
    batch_id text NOT NULL,
    event_type text NOT NULL,
    reason_codes text[] NOT NULL,
    order_item_id_raw text,
    order_id_raw text,
    payload jsonb NOT NULL,
    quarantined_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS silver_quarantine_batch_id_idx
    ON silver.quarantine (batch_id);

CREATE INDEX IF NOT EXISTS silver_quarantine_reason_codes_idx
    ON silver.quarantine USING gin (reason_codes);

ALTER TABLE silver.publish_batches
    ADD COLUMN IF NOT EXISTS accepted_count integer;

ALTER TABLE silver.publish_batches
    ADD COLUMN IF NOT EXISTS quarantined_count integer;
