#!/usr/bin/env bash
# Day 4.1 — Build Gold dims/facts from validated Silver.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/gold/build_gold.py "$@"
