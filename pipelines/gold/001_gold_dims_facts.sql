-- Day 4.1 — Gold dimensional basics (order, product, date, shipping).
-- Source: validated silver.order_events / silver.shipping_outcomes.
-- KPI aggregate tables land in Day 4.2.

CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.publish_runs (
    run_id bigserial PRIMARY KEY,
    silver_fingerprint text NOT NULL UNIQUE,
    built_at timestamptz NOT NULL,
    snapshot_at timestamptz NOT NULL,
    dim_date_rows integer NOT NULL,
    dim_product_rows integer NOT NULL,
    dim_shipping_mode_rows integer NOT NULL,
    dim_market_region_rows integer NOT NULL,
    fact_orders_rows integer NOT NULL,
    fact_order_items_rows integer NOT NULL,
    fact_shipping_outcomes_rows integer NOT NULL,
    notes text
);

CREATE TABLE IF NOT EXISTS gold.dim_date (
    date_key date PRIMARY KEY,
    year integer NOT NULL,
    quarter integer NOT NULL,
    month integer NOT NULL,
    month_name text NOT NULL,
    day integer NOT NULL,
    day_of_week integer NOT NULL,
    day_name text NOT NULL,
    week_of_year integer NOT NULL,
    is_weekend boolean NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.dim_product (
    product_card_id bigint PRIMARY KEY,
    product_name text,
    product_price numeric(18, 4)
);

CREATE TABLE IF NOT EXISTS gold.dim_shipping_mode (
    shipping_mode text PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS gold.dim_market_region (
    market_region_key text PRIMARY KEY,
    market text NOT NULL,
    order_region text,
    order_country text
);

CREATE TABLE IF NOT EXISTS gold.fact_orders (
    order_id bigint PRIMARY KEY,
    order_date_key date NOT NULL REFERENCES gold.dim_date (date_key),
    customer_id bigint,
    order_status text,
    shipping_mode text REFERENCES gold.dim_shipping_mode (shipping_mode),
    market_region_key text REFERENCES gold.dim_market_region (market_region_key),
    market text,
    order_region text,
    order_country text,
    item_count integer NOT NULL,
    units integer NOT NULL,
    revenue numeric(18, 4) NOT NULL,
    profit numeric(18, 4) NOT NULL,
    days_for_shipment_scheduled integer,
    source_batch_id text
);

CREATE INDEX IF NOT EXISTS gold_fact_orders_date_idx
    ON gold.fact_orders (order_date_key);

CREATE INDEX IF NOT EXISTS gold_fact_orders_mode_idx
    ON gold.fact_orders (shipping_mode);

CREATE INDEX IF NOT EXISTS gold_fact_orders_market_idx
    ON gold.fact_orders (market_region_key);

CREATE TABLE IF NOT EXISTS gold.fact_order_items (
    order_item_id bigint PRIMARY KEY,
    order_id bigint NOT NULL REFERENCES gold.fact_orders (order_id),
    order_date_key date NOT NULL REFERENCES gold.dim_date (date_key),
    product_card_id bigint REFERENCES gold.dim_product (product_card_id),
    shipping_mode text REFERENCES gold.dim_shipping_mode (shipping_mode),
    market_region_key text REFERENCES gold.dim_market_region (market_region_key),
    customer_id bigint,
    order_status text,
    order_item_quantity integer,
    order_item_total numeric(18, 4),
    order_profit numeric(18, 4),
    sales numeric(18, 4),
    days_for_shipment_scheduled integer,
    source_batch_id text NOT NULL
);

CREATE INDEX IF NOT EXISTS gold_fact_order_items_order_idx
    ON gold.fact_order_items (order_id);

CREATE INDEX IF NOT EXISTS gold_fact_order_items_date_idx
    ON gold.fact_order_items (order_date_key);

CREATE INDEX IF NOT EXISTS gold_fact_order_items_product_idx
    ON gold.fact_order_items (product_card_id);

CREATE TABLE IF NOT EXISTS gold.fact_shipping_outcomes (
    order_item_id bigint PRIMARY KEY,
    order_id bigint NOT NULL,
    order_date_key date REFERENCES gold.dim_date (date_key),
    shipping_date_key date REFERENCES gold.dim_date (date_key),
    shipping_mode text REFERENCES gold.dim_shipping_mode (shipping_mode),
    days_for_shipment_scheduled integer,
    days_for_shipping_real integer,
    delivery_status text,
    late_delivery_risk boolean,
    source_batch_id text NOT NULL
);

CREATE INDEX IF NOT EXISTS gold_fact_shipping_outcomes_order_idx
    ON gold.fact_shipping_outcomes (order_id);

CREATE INDEX IF NOT EXISTS gold_fact_shipping_outcomes_ship_date_idx
    ON gold.fact_shipping_outcomes (shipping_date_key);

CREATE INDEX IF NOT EXISTS gold_fact_shipping_outcomes_mode_idx
    ON gold.fact_shipping_outcomes (shipping_mode);
