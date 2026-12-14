#!/usr/bin/env bash
# Day 2.3 — restartable replay checkpoint / watermark controls.
# Examples:
#   ./pipelines/replay/run_replay_checkpoint.sh status
#   ./pipelines/replay/run_replay_checkpoint.sh next
#   ./pipelines/replay/run_replay_checkpoint.sh next --count 3
#   ./pipelines/replay/run_replay_checkpoint.sh reset --to-seq 0 --clear-incoming
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$ROOT/pipelines/replay/replay_checkpoint.py" "$@"
