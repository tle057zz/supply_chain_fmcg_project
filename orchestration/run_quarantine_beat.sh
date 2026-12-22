#!/usr/bin/env bash
# Day 10.5 — show quarantine, then restore the same order batch.
# Injection is in memory only. Bronze stays unchanged. Gold is not rebuilt.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

BATCH_ID="transactions_order_2015-01-30_0006"
ACTION=""

usage() {
  cat <<'EOF'
Quarantine beat for the demo order batch.

  ./orchestration/run_quarantine_beat.sh inject
  ./orchestration/run_quarantine_beat.sh restore
  ./orchestration/run_quarantine_beat.sh inject --batch-id <order-batch>

inject rebuilds Silver for that order batch with in-memory violations.
restore rebuilds the same batch without those violations.
Open /operations between the two commands.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    inject|restore)
      ACTION="$1"
      shift
      ;;
    --batch-id)
      BATCH_ID="${2:-}"
      if [[ -z "$BATCH_ID" ]]; then
        echo "--batch-id needs a batch id" >&2
        exit 2
      fi
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "$ACTION" ]]; then
  usage >&2
  exit 2
fi

ARGS=(--replace --batch-id "$BATCH_ID")
if [[ "$ACTION" == "inject" ]]; then
  ARGS+=(--inject-violations)
fi

echo "action=${ACTION} batch_id=${BATCH_ID}"
python3 pipelines/silver/build_silver.py "${ARGS[@]}"
echo "Open /operations. restore returns the accepted rows."
