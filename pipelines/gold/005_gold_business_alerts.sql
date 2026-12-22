-- Day 8.2 — Business alerts for a late-shipping jump.
-- Valid late rows stay in gold.fact_shipping_outcomes. This table is not quarantine.
-- One row per metric, scope, and batch. A later snapshot keeps that row.
-- Detecting the same incident again does not insert a second row.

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
    UNIQUE (metric, scope, batch_id)
);

CREATE INDEX IF NOT EXISTS gold_business_alerts_snapshot_idx
    ON gold.business_alerts (snapshot_at);

-- Existing warehouses were unique on (snapshot_at, metric, scope).
DO $$
DECLARE
    constraint_name text;
    drop_id bigint;
BEGIN
    IF to_regclass('gold.ai_recommendations') IS NOT NULL THEN
        FOR drop_id IN
            SELECT DISTINCT a.alert_id
            FROM gold.business_alerts a
            JOIN gold.business_alerts b
              ON a.metric = b.metric
             AND a.scope = b.scope
             AND a.batch_id = b.batch_id
             AND a.alert_id <> b.alert_id
            WHERE a.alert_id <> (
                SELECT COALESCE(
                    (
                        SELECT r.alert_id
                        FROM gold.ai_recommendations r
                        JOIN gold.business_alerts c ON c.alert_id = r.alert_id
                        WHERE c.metric = a.metric
                          AND c.scope = a.scope
                          AND c.batch_id = a.batch_id
                        ORDER BY r.recommendation_id
                        LIMIT 1
                    ),
                    (
                        SELECT MIN(c.alert_id)
                        FROM gold.business_alerts c
                        WHERE c.metric = a.metric
                          AND c.scope = a.scope
                          AND c.batch_id = a.batch_id
                    )
                )
            )
        LOOP
            IF to_regclass('gold.action_tasks') IS NOT NULL THEN
                DELETE FROM gold.action_tasks t
                USING gold.ai_recommendations r
                WHERE t.recommendation_id = r.recommendation_id
                  AND r.alert_id = drop_id;
            END IF;
            IF to_regclass('gold.decision_history') IS NOT NULL THEN
                DELETE FROM gold.decision_history h
                USING gold.ai_recommendations r
                WHERE h.recommendation_id = r.recommendation_id
                  AND r.alert_id = drop_id;
            END IF;
            DELETE FROM gold.ai_recommendations WHERE alert_id = drop_id;
            DELETE FROM gold.business_alerts WHERE alert_id = drop_id;
        END LOOP;
    ELSE
        DELETE FROM gold.business_alerts a
        USING gold.business_alerts b
        WHERE a.metric = b.metric
          AND a.scope = b.scope
          AND a.batch_id = b.batch_id
          AND a.alert_id > b.alert_id;
    END IF;

    FOR constraint_name IN
        SELECT con.conname
        FROM pg_constraint con
        JOIN pg_class rel ON rel.oid = con.conrelid
        JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
        WHERE nsp.nspname = 'gold'
          AND rel.relname = 'business_alerts'
          AND con.contype = 'u'
          AND pg_get_constraintdef(con.oid) NOT ILIKE '%batch_id%'
    LOOP
        EXECUTE format(
            'ALTER TABLE gold.business_alerts DROP CONSTRAINT %I',
            constraint_name
        );
    END LOOP;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint con
        JOIN pg_class rel ON rel.oid = con.conrelid
        JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
        WHERE nsp.nspname = 'gold'
          AND rel.relname = 'business_alerts'
          AND con.contype = 'u'
          AND pg_get_constraintdef(con.oid) ILIKE '%batch_id%'
    ) THEN
        ALTER TABLE gold.business_alerts
            ADD CONSTRAINT business_alerts_metric_scope_batch_key
            UNIQUE (metric, scope, batch_id);
    END IF;
END $$;
