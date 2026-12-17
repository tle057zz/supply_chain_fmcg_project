#!/usr/bin/env bash
# Day 5.3 — scheduled run-once ticks with durable run history.
# Examples:
#   ./orchestration/run_schedule.sh --ticks 2 --interval-seconds 5
#   ./orchestration/run_schedule.sh --interval-seconds 300
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec python3 -m orchestration.schedule "$@"
