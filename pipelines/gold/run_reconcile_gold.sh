#!/usr/bin/env bash
# Day 4.3 — Reconcile Gold KPIs vs Silver / Bronze catalog refs.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/gold/reconcile_gold.py "$@"
