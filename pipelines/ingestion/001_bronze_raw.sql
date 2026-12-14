-- Raw source tables. Values stay text so the first load matches the CSVs exactly.
-- Typed models belong in a later silver/gold step.

CREATE SCHEMA IF NOT EXISTS bronze;

DROP TABLE IF EXISTS bronze.order_items;
CREATE TABLE bronze.order_items (
    type text,
    days_for_shipping_real text,
    days_for_shipment_scheduled text,
    benefit_per_order text,
    sales_per_customer text,
    delivery_status text,
    late_delivery_risk text,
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
    shipping_date text,
    shipping_mode text
);

DROP TABLE IF EXISTS bronze.access_logs;
CREATE TABLE bronze.access_logs (
    product text,
    category text,
    event_date text,
    month text,
    hour text,
    department text,
    ip text,
    url text
);

DROP TABLE IF EXISTS bronze.data_dictionary;
CREATE TABLE bronze.data_dictionary (
    field_name text,
    description text
);
