#!/usr/bin/env bash
# Day 5.4 — unattended schedule proof (disposable Postgres + synthetic batches).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec python3 -m orchestration.prove_day5 "$@"
