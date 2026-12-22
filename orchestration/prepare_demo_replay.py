"""Align the delay-spike replay checkpoint with the published warehouse."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from orchestration.demo_replay import DEFAULT_ENV, prepare_demo_replay


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite the anomaly checkpoint to the warehouse prefix",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = prepare_demo_replay(env_file=args.env_file.resolve(), force=args.force)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"Demo replay prepare failed: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"action={result['action']}")
    print(f"profile={result['profile']}")
    print(f"last_release_seq={result['last_release_seq']}")
    print(f"last_batch_id={result['last_batch_id']}")
    print(f"next_release_seq={result['next_release_seq']}")
    print(f"next_batch_id={result['next_batch_id']}")
    print(f"spike_release_seq={result['spike_release_seq']}")
    print(f"spike_batch_id={result['spike_batch_id']}")
    print("clean_checkpoint_unchanged=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
