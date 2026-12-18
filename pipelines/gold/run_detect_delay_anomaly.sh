#!/usr/bin/env bash
# Day 8.2 — Alert when the latest outcome batch jumps above earlier ones.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/gold/detect_delay_anomaly.py "$@"
