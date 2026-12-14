#!/usr/bin/env bash
# Load data/original CSVs into the local supplychain database.
# Source files are read only; this script does not modify them.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOST="${PGHOST:-127.0.0.1}"
PORT="${PGPORT:-5432}"
USER_NAME="${PGUSER:-thanhle}"
DB_NAME="${PGDATABASE:-supplychain}"

PSQL=(psql -h "$HOST" -p "$PORT" -U "$USER_NAME" -v ON_ERROR_STOP=1)

if ! "${PSQL[@]}" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
  "${PSQL[@]}" -d postgres -c "CREATE DATABASE ${DB_NAME}"
fi

"${PSQL[@]}" -d "$DB_NAME" -f "$ROOT/pipelines/ingestion/001_bronze_raw.sql"

"${PSQL[@]}" -d "$DB_NAME" -c "\\copy bronze.order_items FROM '$ROOT/data/original/DataCoSupplyChainDataset.csv' WITH (FORMAT csv, HEADER true, ENCODING 'LATIN1')"
"${PSQL[@]}" -d "$DB_NAME" -c "\\copy bronze.access_logs FROM '$ROOT/data/original/tokenized_access_logs.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')"
"${PSQL[@]}" -d "$DB_NAME" -c "\\copy bronze.data_dictionary FROM '$ROOT/data/original/DescriptionDataCoSupplyChain.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')"

"${PSQL[@]}" -d "$DB_NAME" -c "
SELECT 'order_items' AS table_name, count(*) FROM bronze.order_items
UNION ALL
SELECT 'access_logs', count(*) FROM bronze.access_logs
UNION ALL
SELECT 'data_dictionary', count(*) FROM bronze.data_dictionary
ORDER BY 1;
"
