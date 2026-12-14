#!/usr/bin/env bash
# Profile data/original CSVs and refresh Day 1 report artifacts.
# Does not modify source files under data/original/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 "$ROOT/pipelines/profiling/profile_sources.py" "$@"
