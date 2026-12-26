-- Chart metrics published from the current Gold snapshot.
-- Pandas builds these grains in publish_chart_metrics.py.
-- The API filters and rolls them up. It does not recompute from fact tables.

CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.chart_publish (
    snapshot_at timestamptz PRIMARY KEY,
    published_at timestamptz NOT NULL,
    mode_rows integer NOT NULL,
    monthly_order_rows integer NOT NULL,
    monthly_late_rows integer NOT NULL,
    region_rows integer NOT NULL
);

ALTER TABLE gold.chart_publish
    ADD COLUMN IF NOT EXISTS daily_rows integer;

CREATE TABLE IF NOT EXISTS gold.chart_by_market_mode (
    snapshot_at timestamptz NOT NULL,
    market text NOT NULL,
    shipping_mode text NOT NULL,
    orders bigint NOT NULL,
    units bigint NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    outcome_count bigint NOT NULL,
    late_count bigint NOT NULL,
    late_shipping_rate numeric(12, 8),
    duration_count bigint NOT NULL,
    scheduled_days_sum numeric(18, 4) NOT NULL,
    real_days_sum numeric(18, 4) NOT NULL,
    slower_count bigint NOT NULL,
    equal_count bigint NOT NULL,
    faster_count bigint NOT NULL,
    PRIMARY KEY (snapshot_at, market, shipping_mode)
);

CREATE TABLE IF NOT EXISTS gold.chart_monthly_orders (
    snapshot_at timestamptz NOT NULL,
    month_start date NOT NULL,
    market text NOT NULL,
    shipping_mode text NOT NULL,
    orders bigint NOT NULL,
    units bigint NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    PRIMARY KEY (snapshot_at, month_start, market, shipping_mode)
);

CREATE TABLE IF NOT EXISTS gold.chart_monthly_late (
    snapshot_at timestamptz NOT NULL,
    month_start date NOT NULL,
    market text NOT NULL,
    shipping_mode text NOT NULL,
    outcome_count bigint NOT NULL,
    late_count bigint NOT NULL,
    late_shipping_rate numeric(12, 8),
    PRIMARY KEY (snapshot_at, month_start, market, shipping_mode)
);

CREATE TABLE IF NOT EXISTS gold.chart_by_region (
    snapshot_at timestamptz NOT NULL,
    market text NOT NULL,
    order_region text NOT NULL,
    orders bigint NOT NULL,
    units bigint NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    outcome_count bigint NOT NULL,
    late_count bigint NOT NULL,
    late_shipping_rate numeric(12, 8),
    PRIMARY KEY (snapshot_at, market, order_region)
);

-- Day-level slice used when Overview or Orders filters by region, status, or date.
CREATE TABLE IF NOT EXISTS gold.chart_daily (
    snapshot_at timestamptz NOT NULL,
    order_date date NOT NULL,
    market text NOT NULL,
    shipping_mode text NOT NULL,
    order_region text NOT NULL,
    order_status text NOT NULL,
    orders bigint NOT NULL,
    units bigint NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    outcome_count bigint NOT NULL,
    late_count bigint NOT NULL,
    late_shipping_rate numeric(12, 8),
    duration_count bigint NOT NULL,
    scheduled_days_sum numeric(18, 4) NOT NULL,
    real_days_sum numeric(18, 4) NOT NULL,
    slower_count bigint NOT NULL,
    equal_count bigint NOT NULL,
    faster_count bigint NOT NULL,
    PRIMARY KEY (
        snapshot_at, order_date, market, shipping_mode, order_region, order_status
    )
);
