#!/usr/bin/env bash
# Day 3.1 — Idempotent Bronze ingest for incoming batches.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/ingestion/ingest_bronze_batch.py "$@"
