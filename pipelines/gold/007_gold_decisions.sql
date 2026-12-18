-- Day 9.3 — Approve or reject a recommendation, then assign a task.
-- A decision updates status and appends gold.decision_history.
-- It does not change shipping outcomes, orders, or prices.
-- A task can be stored only after the recommendation is approved.

DO $$
DECLARE
    constraint_name text;
BEGIN
    FOR constraint_name IN
        SELECT con.conname
        FROM pg_constraint con
        JOIN pg_class rel ON rel.oid = con.conrelid
        JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
        WHERE nsp.nspname = 'gold'
          AND rel.relname = 'ai_recommendations'
          AND con.contype = 'c'
          AND pg_get_constraintdef(con.oid) ILIKE '%status%'
    LOOP
        EXECUTE format(
            'ALTER TABLE gold.ai_recommendations DROP CONSTRAINT %I',
            constraint_name
        );
    END LOOP;
END $$;

ALTER TABLE gold.ai_recommendations
    ADD CONSTRAINT ai_recommendations_status_check
    CHECK (status IN ('pending_review', 'approved', 'rejected', 'assigned'));

CREATE TABLE IF NOT EXISTS gold.decision_history (
    decision_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recommendation_id bigint NOT NULL REFERENCES gold.ai_recommendations (recommendation_id),
    from_status text NOT NULL,
    to_status text NOT NULL,
    reviewer text NOT NULL,
    rationale text NOT NULL,
    evidence jsonb NOT NULL,
    decided_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS gold_decision_history_recommendation_idx
    ON gold.decision_history (recommendation_id, decision_id);

CREATE TABLE IF NOT EXISTS gold.action_tasks (
    task_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recommendation_id bigint NOT NULL UNIQUE REFERENCES gold.ai_recommendations (recommendation_id),
    owner text NOT NULL,
    due_date date NOT NULL,
    reviewer text NOT NULL,
    rationale text NOT NULL,
    status text NOT NULL CHECK (status = 'open'),
    created_at timestamptz NOT NULL
);
