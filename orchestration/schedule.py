"""Timer loop that calls the same run-once job on an interval."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

from orchestration.demo_replay import DEMO_PROFILE, KNOWN_PROFILES
from orchestration.run_once import (
    DEFAULT_ENV,
    HISTORY_NAME,
    execute_run,
    resolve_replay_dirs,
    utc_now,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        choices=KNOWN_PROFILES,
        default=DEMO_PROFILE,
        help="Replay profile (default: anomaly_delay_spike)",
    )
    parser.add_argument("--events-dir", type=Path, default=None)
    parser.add_argument("--incoming-dir", type=Path, default=None)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument(
        "--history",
        type=Path,
        default=None,
        help="JSONL run history path (default: <events-dir>/run_history.jsonl)",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=300.0,
        help="Seconds between ticks (default: 300 = 5 minutes)",
    )
    parser.add_argument(
        "--ticks",
        type=int,
        default=0,
        help="Stop after N ticks (0 = run forever)",
    )
    args = parser.parse_args()
    if args.interval_seconds <= 0:
        raise SystemExit("--interval-seconds must be > 0")
    if args.ticks < 0:
        raise SystemExit("--ticks must be >= 0")

    events_dir, incoming_dir = resolve_replay_dirs(
        args.profile, args.events_dir, args.incoming_dir
    )
    env_file = args.env_file.resolve()
    history = args.history.resolve() if args.history else (events_dir / HISTORY_NAME)

    tick = 0
    try:
        while True:
            tick += 1
            print(
                f"\n======== schedule tick {tick} at {utc_now()} "
                f"(interval={args.interval_seconds}s) ========",
                flush=True,
            )
            exit_code = 0
            try:
                record = execute_run(
                    events_dir,
                    incoming_dir,
                    env_file,
                    history_path=history,
                )
                status = record.get("status")
                print(
                    f"[schedule] tick={tick} status={status} "
                    f"batch={record.get('batch_id')} "
                    f"release_seq={record.get('release_seq')} "
                    f"recovered={record.get('recovered')} "
                    f"snapshot_at={record.get('snapshot_at')}",
                    flush=True,
                )
            except (OSError, ValueError, KeyError, RuntimeError) as exc:
                exit_code = 1
                print(f"[schedule] tick={tick} failed: {exc}", file=sys.stderr, flush=True)

            if args.ticks and tick >= args.ticks:
                print(f"[schedule] finished after {tick} tick(s).", flush=True)
                return exit_code

            print(
                f"[schedule] sleeping {args.interval_seconds}s until next tick…",
                flush=True,
            )
            time.sleep(args.interval_seconds)
    except KeyboardInterrupt:
        print("\n[schedule] stopped.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
