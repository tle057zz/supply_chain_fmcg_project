#!/usr/bin/env bash
# Day 10.3 — release the delay-spike demo through sequence 12 and confirm the incident.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec python3 -m orchestration.demo_path "$@"
