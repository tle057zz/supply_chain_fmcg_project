#!/usr/bin/env bash
# Day 2.1 — split Render bronze.order_items into chronological ~1k-row batches.
# Reads pipelines/ingestion/.db_env (gitignored). Does not modify Bronze or data/original/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$ROOT/pipelines/replay/split_chronological_batches.py" "$@"
