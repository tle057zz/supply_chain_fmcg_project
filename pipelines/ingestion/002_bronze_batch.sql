-- Day 3.1 — Bronze tables for per-batch replay ingest.
-- Separate from Day 1 seed tables (bronze.order_items / access_logs / data_dictionary).
-- Values stay text; Silver typing comes later. Idempotency is by batch_id.

CREATE SCHEMA IF NOT EXISTS bronze;

CREATE TABLE IF NOT EXISTS bronze.ingest_batches (
    batch_id text PRIMARY KEY,
    source_name text,
    event_type text NOT NULL,
    schema_version text NOT NULL,
    checksum text NOT NULL,
    row_count integer NOT NULL,
    event_time_start text,
    event_time_end text,
    release_seq integer,
    replay_profile text,
    payload_name text,
    status text NOT NULL,
    ingestion_time timestamptz NOT NULL,
    notes text
);

CREATE TABLE IF NOT EXISTS bronze.order_events (
    batch_id text NOT NULL,
    type text,
    days_for_shipment_scheduled text,
    benefit_per_order text,
    sales_per_customer text,
    category_id text,
    category_name text,
    customer_city text,
    customer_country text,
    customer_email text,
    customer_fname text,
    customer_id text,
    customer_lname text,
    customer_password text,
    customer_segment text,
    customer_state text,
    customer_street text,
    customer_zipcode text,
    department_id text,
    department_name text,
    latitude text,
    longitude text,
    market text,
    order_city text,
    order_country text,
    order_customer_id text,
    order_date text,
    order_id text,
    order_item_cardprod_id text,
    order_item_discount text,
    order_item_discount_rate text,
    order_item_id text,
    order_item_product_price text,
    order_item_profit_ratio text,
    order_item_quantity text,
    sales text,
    order_item_total text,
    order_profit_per_order text,
    order_region text,
    order_state text,
    order_status text,
    order_zipcode text,
    product_card_id text,
    product_category_id text,
    product_description text,
    product_image text,
    product_name text,
    product_price text,
    product_status text,
    shipping_mode text
);

CREATE INDEX IF NOT EXISTS order_events_batch_id_idx
    ON bronze.order_events (batch_id);

CREATE TABLE IF NOT EXISTS bronze.shipping_outcomes (
    batch_id text NOT NULL,
    order_item_id text,
    order_id text,
    order_date text,
    shipping_date text,
    days_for_shipment_scheduled text,
    days_for_shipping_real text,
    shipping_mode text,
    delivery_status text,
    late_delivery_risk text
);

CREATE INDEX IF NOT EXISTS shipping_outcomes_batch_id_idx
    ON bronze.shipping_outcomes (batch_id);
