-- Replay catalog for hosted inject/reset.
-- Batch payloads live here so the API does not need local event files.
-- injected is FALSE until that sequence is published, then TRUE.
-- Reset sets every injected flag back to FALSE and returns the checkpoint to 0.

CREATE SCHEMA IF NOT EXISTS replay;

CREATE TABLE IF NOT EXISTS replay.batches (
    profile text NOT NULL,
    release_seq integer NOT NULL,
    batch_id text NOT NULL,
    event_type text NOT NULL,
    schema_version text NOT NULL,
    checksum text NOT NULL,
    row_count integer NOT NULL,
    event_time_start text,
    event_time_end text,
    watermark_after text,
    source_name text,
    payload bytea NOT NULL,
    sidecar jsonb NOT NULL,
    injected boolean NOT NULL DEFAULT FALSE,
    injected_at timestamptz,
    PRIMARY KEY (profile, release_seq),
    UNIQUE (profile, batch_id)
);

CREATE INDEX IF NOT EXISTS replay_batches_injected_idx
    ON replay.batches (profile, injected, release_seq);

CREATE TABLE IF NOT EXISTS replay.checkpoint (
    profile text PRIMARY KEY,
    last_release_seq integer NOT NULL,
    last_batch_id text,
    watermark text,
    total_steps integer NOT NULL,
    released_count integer NOT NULL,
    status text NOT NULL,
    updated_at timestamptz NOT NULL,
    notes text
);

CREATE TABLE IF NOT EXISTS replay.pending (
    profile text PRIMARY KEY,
    release_seq integer NOT NULL,
    batch_id text NOT NULL,
    started_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS replay.progress (
    profile text PRIMARY KEY,
    payload jsonb NOT NULL,
    updated_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS replay.run_history (
    id bigserial PRIMARY KEY,
    profile text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL
);

CREATE INDEX IF NOT EXISTS replay_run_history_profile_id_idx
    ON replay.run_history (profile, id DESC);
