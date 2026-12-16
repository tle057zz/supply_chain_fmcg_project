-- Day 3.2 — Silver typed / standardized tables.
-- Source: bronze.order_events / bronze.shipping_outcomes (batch replay).
-- Validation + quarantine land in Day 3.3; cast failures become NULL here.

CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.publish_batches (
    batch_id text PRIMARY KEY,
    event_type text NOT NULL,
    bronze_checksum text NOT NULL,
    row_count integer NOT NULL,
    null_key_count integer NOT NULL DEFAULT 0,
    published_at timestamptz NOT NULL,
    notes text
);

CREATE TABLE IF NOT EXISTS silver.order_events (
    batch_id text NOT NULL,
    order_item_id bigint,
    order_id bigint,
    order_date timestamp without time zone,
    order_item_quantity integer,
    order_item_total numeric(18, 4),
    order_profit numeric(18, 4),
    sales numeric(18, 4),
    days_for_shipment_scheduled integer,
    shipping_mode text,
    market text,
    order_status text,
    order_region text,
    order_country text,
    customer_id bigint,
    customer_segment text,
    product_card_id bigint,
    product_name text,
    product_price numeric(18, 4)
);

CREATE INDEX IF NOT EXISTS silver_order_events_batch_id_idx
    ON silver.order_events (batch_id);

CREATE INDEX IF NOT EXISTS silver_order_events_order_id_idx
    ON silver.order_events (order_id);

CREATE TABLE IF NOT EXISTS silver.shipping_outcomes (
    batch_id text NOT NULL,
    order_item_id bigint,
    order_id bigint,
    order_date timestamp without time zone,
    shipping_date timestamp without time zone,
    days_for_shipment_scheduled integer,
    days_for_shipping_real integer,
    shipping_mode text,
    delivery_status text,
    late_delivery_risk boolean
);

CREATE INDEX IF NOT EXISTS silver_shipping_outcomes_batch_id_idx
    ON silver.shipping_outcomes (batch_id);

CREATE INDEX IF NOT EXISTS silver_shipping_outcomes_order_item_id_idx
    ON silver.shipping_outcomes (order_item_id);
