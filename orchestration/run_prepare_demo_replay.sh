#!/usr/bin/env bash
# Day 10.1 — align the delay-spike replay checkpoint with the warehouse.
# Leaves data/batches/events/clean/checkpoint.json unchanged.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec python3 -m orchestration.prepare_demo_replay "$@"
