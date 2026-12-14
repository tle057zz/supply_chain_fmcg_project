#!/usr/bin/env bash
# Day 2.2 — split Day 2.1 batches into order vs shipping-outcome event batches.
# Default input: data/batches/clean/. Optional: --from-render for Bronze.
# Does not modify Bronze or data/original/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$ROOT/pipelines/replay/split_order_outcome_events.py" "$@"
