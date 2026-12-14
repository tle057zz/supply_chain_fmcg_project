#!/usr/bin/env bash
# Day 2.4 — build anomaly_delay_spike profile from clean event batches.
# Does not modify the clean profile, Bronze, or data/original/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$ROOT/pipelines/replay/build_anomaly_profiles.py" "$@"
