#!/usr/bin/env bash
# Publish pandas chart grains for the current Gold snapshot.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
exec python3 pipelines/gold/publish_chart_metrics.py "$@"
