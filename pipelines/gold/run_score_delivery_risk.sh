#!/usr/bin/env bash
# Day 8.1 — Publish baseline late-shipping risk for the current Gold snapshot.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/gold/score_delivery_risk.py "$@"
