#!/usr/bin/env bash
# Day 3.2 — Build typed Silver from accepted Bronze batches.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/silver/build_silver.py "$@"
