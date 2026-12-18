#!/usr/bin/env bash
# Day 9.2 — Save one pending recommendation per current-snapshot alert.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/gold/publish_recommendations.py "$@"
