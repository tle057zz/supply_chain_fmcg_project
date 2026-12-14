#!/usr/bin/env python3
"""Day 2.3 — Restartable replay checkpoint / watermark.

Reads Day 2.2 `release_schedule.json`, persists checkpoint state, and releases
the next batch(es) into an incoming folder. A failed release does not advance
the checkpoint, so retry resumes at the same step.

Checkpoint fields:
  - last_release_seq (0 = nothing released yet)
  - last_batch_id
  - watermark (simulation clock after last accepted batch)
  - status / updated_at / history summary

Note on watermark vs contract §5.6: order and outcome streams overlap in event
time, so replay gating is by contiguous `release_seq`, not
`event_time_start >= watermark`. The watermark is the demo "as of" clock.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


@dataclass
class Checkpoint:
    schema_version: str
    profile: str
    schedule_path: str
    events_dir: str
    incoming_dir: str
    last_release_seq: int
    last_batch_id: str | None
    watermark: str | None
    total_steps: int
    released_count: int
    status: str
    updated_at: str
    notes: str

    @staticmethod
    def initial(
        *,
        profile: str,
        schedule_path: Path,
        events_dir: Path,
        incoming_dir: Path,
        total_steps: int,
    ) -> "Checkpoint":
        return Checkpoint(
            schema_version="replay_checkpoint_v0",
            profile=profile,
            schedule_path=str(schedule_path),
            events_dir=str(events_dir),
            incoming_dir=str(incoming_dir),
            last_release_seq=0,
            last_batch_id=None,
            watermark=None,
            total_steps=total_steps,
            released_count=0,
            status="ready",
            updated_at=utc_now(),
            notes=(
                "Watermark is null until the first accepted release. "
                "Replay advances by release_seq from release_schedule.json."
            ),
        )


def load_schedule(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise SystemExit(
            f"Missing release schedule: {path}\n"
            "Run ./pipelines/replay/run_split_order_outcome.sh first."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    steps = data.get("steps") or []
    if not steps:
        raise SystemExit(f"No steps in {path}")
    # Ensure contiguous release_seq starting at 1.
    for i, step in enumerate(steps, start=1):
        if int(step["release_seq"]) != i:
            raise SystemExit(
                f"release_schedule not contiguous at index {i}: "
                f"found release_seq={step.get('release_seq')}"
            )
    return steps


def load_checkpoint(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_checkpoint(path: Path, checkpoint: Checkpoint) -> None:
    atomic_write_json(path, asdict(checkpoint))


def append_history(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def sidecar_for_payload(events_dir: Path, payload_file: str) -> Path:
    # batches/foo.csv -> batches/foo.json
    payload_path = events_dir / payload_file
    return payload_path.with_suffix(".json")


def verify_step(events_dir: Path, step: dict[str, Any]) -> dict[str, Any]:
    payload_path = events_dir / step["payload_file"]
    if not payload_path.is_file():
        raise SystemExit(f"Missing payload: {payload_path}")

    sidecar_path = sidecar_for_payload(events_dir, step["payload_file"])
    if not sidecar_path.is_file():
        raise SystemExit(f"Missing batch sidecar: {sidecar_path}")

    meta = json.loads(sidecar_path.read_text(encoding="utf-8"))
    expected_checksum = meta.get("checksum")
    if not expected_checksum:
        raise SystemExit(f"Sidecar missing checksum: {sidecar_path}")

    actual = sha256_file(payload_path)
    if actual != expected_checksum:
        raise SystemExit(
            f"Checksum mismatch for {step['batch_id']}:\n"
            f"  expected {expected_checksum}\n"
            f"  actual   {actual}"
        )

    row_count_meta = int(meta.get("row_count") or -1)
    row_count_step = int(step.get("row_count") or -1)
    if row_count_meta != row_count_step:
        raise SystemExit(
            f"row_count mismatch for {step['batch_id']}: "
            f"sidecar={row_count_meta} schedule={row_count_step}"
        )

    if meta.get("batch_id") != step["batch_id"]:
        raise SystemExit(
            f"batch_id mismatch: sidecar={meta.get('batch_id')} "
            f"schedule={step['batch_id']}"
        )

    return {
        "payload_path": str(payload_path),
        "sidecar_path": str(sidecar_path),
        "checksum": actual,
        "schema_version": meta.get("schema_version"),
        "row_count": row_count_meta,
    }


def release_step(
    *,
    events_dir: Path,
    incoming_dir: Path,
    step: dict[str, Any],
    dry_run: bool,
) -> dict[str, Any]:
    verified = verify_step(events_dir, step)
    receipt = {
        "released_at": utc_now(),
        "release_seq": step["release_seq"],
        "batch_id": step["batch_id"],
        "event_type": step["event_type"],
        "event_time_start": step["event_time_start"],
        "event_time_end": step["event_time_end"],
        "watermark_after": step["watermark_after"],
        "row_count": step["row_count"],
        "payload_file": step["payload_file"],
        "checksum": verified["checksum"],
        "schema_version": verified["schema_version"],
        "dry_run": dry_run,
    }

    if dry_run:
        return receipt

    incoming_dir.mkdir(parents=True, exist_ok=True)
    src = Path(verified["payload_path"])
    dest_payload = incoming_dir / src.name
    dest_receipt = incoming_dir / f"{step['batch_id']}.release.json"

    # Copy payload bytes (do not move source batches).
    shutil.copy2(src, dest_payload)
    # Re-check copied bytes match expected checksum.
    copied = sha256_file(dest_payload)
    if copied != verified["checksum"]:
        dest_payload.unlink(missing_ok=True)
        raise SystemExit(f"Incoming copy checksum failed for {step['batch_id']}")

    receipt["incoming_payload"] = str(dest_payload)
    atomic_write_json(dest_receipt, receipt)
    receipt["incoming_receipt"] = str(dest_receipt)
    return receipt


def ensure_checkpoint(
    *,
    checkpoint_path: Path,
    schedule_path: Path,
    events_dir: Path,
    incoming_dir: Path,
    profile: str,
    steps: list[dict[str, Any]],
) -> Checkpoint:
    existing = load_checkpoint(checkpoint_path)
    if existing is None:
        cp = Checkpoint.initial(
            profile=profile,
            schedule_path=schedule_path,
            events_dir=events_dir,
            incoming_dir=incoming_dir,
            total_steps=len(steps),
        )
        save_checkpoint(checkpoint_path, cp)
        return cp

    cp = Checkpoint(**{k: existing[k] for k in Checkpoint.__dataclass_fields__})
    # Keep total_steps in sync if schedule regenerated.
    if cp.total_steps != len(steps):
        cp.total_steps = len(steps)
        cp.updated_at = utc_now()
        save_checkpoint(checkpoint_path, cp)
    return cp


def print_status(
    cp: Checkpoint,
    steps: list[dict[str, Any]],
    *,
    checkpoint_path: Path | None = None,
) -> None:
    nxt = None
    if cp.last_release_seq < len(steps):
        nxt = steps[cp.last_release_seq]
    print(f"profile:           {cp.profile}")
    print(f"status:            {cp.status}")
    print(f"last_release_seq:  {cp.last_release_seq} / {cp.total_steps}")
    print(f"last_batch_id:     {cp.last_batch_id}")
    print(f"watermark:         {cp.watermark}")
    print(f"released_count:    {cp.released_count}")
    print(f"updated_at:        {cp.updated_at}")
    if checkpoint_path is not None:
        print(f"checkpoint:        {checkpoint_path}")
    if nxt is None:
        print("next:              (complete — no more steps)")
    else:
        print(
            f"next:              seq={nxt['release_seq']} "
            f"{nxt['batch_id']} ({nxt['event_type']}) "
            f"→ watermark {nxt['watermark_after']}"
        )


def cmd_status(args: argparse.Namespace) -> int:
    steps, cp, paths = bootstrap(args)
    print_status(cp, steps, checkpoint_path=paths["checkpoint_path"])
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    steps, cp, paths = bootstrap(args)
    count = max(1, int(args.count))
    if cp.last_release_seq >= len(steps):
        print("Replay complete — nothing to release.")
        print_status(cp, steps, checkpoint_path=paths["checkpoint_path"])
        return 0

    released: list[dict[str, Any]] = []
    for _ in range(count):
        if cp.last_release_seq >= len(steps):
            break
        step = steps[cp.last_release_seq]
        print(
            f"Releasing seq={step['release_seq']} {step['batch_id']} "
            f"({step['event_type']}) ..."
        )
        try:
            receipt = release_step(
                events_dir=paths["events_dir"],
                incoming_dir=paths["incoming_dir"],
                step=step,
                dry_run=args.dry_run,
            )
        except SystemExit as exc:
            cp.status = "failed"
            cp.updated_at = utc_now()
            save_checkpoint(paths["checkpoint_path"], cp)
            append_history(
                paths["history_path"],
                {
                    "at": utc_now(),
                    "action": "release_failed",
                    "release_seq": step["release_seq"],
                    "batch_id": step["batch_id"],
                    "error": str(exc),
                    "watermark_unchanged": cp.watermark,
                },
            )
            print(f"FAILED: {exc}", file=sys.stderr)
            print("Checkpoint not advanced — safe to retry.")
            return 1

        released.append(receipt)
        append_history(
            paths["history_path"],
            {
                "at": utc_now(),
                "action": "release_dry_run" if args.dry_run else "release_accepted",
                **{k: receipt[k] for k in (
                    "release_seq",
                    "batch_id",
                    "event_type",
                    "watermark_after",
                    "checksum",
                    "row_count",
                )},
            },
        )

        if args.dry_run:
            print(
                f"  dry-run ok — would advance watermark → {step['watermark_after']}"
            )
            continue

        cp.last_release_seq = int(step["release_seq"])
        cp.last_batch_id = step["batch_id"]
        cp.watermark = step["watermark_after"]
        cp.released_count += 1
        cp.status = "ready" if cp.last_release_seq < len(steps) else "complete"
        cp.updated_at = utc_now()
        save_checkpoint(paths["checkpoint_path"], cp)
        print(
            f"  accepted → incoming/{Path(step['payload_file']).name} "
            f"| watermark={cp.watermark}"
        )

    print()
    print_status(cp, steps, checkpoint_path=paths["checkpoint_path"])
    print(f"history:           {paths['history_path']}")
    if args.dry_run:
        print("Dry-run only — checkpoint unchanged.")
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    steps, cp, paths = bootstrap(args)
    to_seq = int(args.to_seq)
    if to_seq < 0 or to_seq > len(steps):
        raise SystemExit(f"--to-seq must be between 0 and {len(steps)}")

    if to_seq == 0:
        cp.last_release_seq = 0
        cp.last_batch_id = None
        cp.watermark = None
        cp.released_count = 0
        cp.status = "ready"
    else:
        step = steps[to_seq - 1]
        cp.last_release_seq = to_seq
        cp.last_batch_id = step["batch_id"]
        cp.watermark = step["watermark_after"]
        cp.released_count = to_seq
        cp.status = "ready" if to_seq < len(steps) else "complete"

    cp.updated_at = utc_now()
    save_checkpoint(paths["checkpoint_path"], cp)
    append_history(
        paths["history_path"],
        {
            "at": utc_now(),
            "action": "reset",
            "to_seq": to_seq,
            "last_batch_id": cp.last_batch_id,
            "watermark": cp.watermark,
        },
    )

    if args.clear_incoming and paths["incoming_dir"].exists():
        removed = 0
        for child in paths["incoming_dir"].iterdir():
            if child.is_file():
                child.unlink()
                removed += 1
        print(f"Cleared {removed} file(s) from {paths['incoming_dir']}")

    print(f"Checkpoint reset to release_seq={to_seq}")
    print_status(cp, steps, checkpoint_path=paths["checkpoint_path"])
    return 0


def bootstrap(
    args: argparse.Namespace,
) -> tuple[list[dict[str, Any]], Checkpoint, dict[str, Path]]:
    events_dir: Path = args.events_dir
    schedule_path = args.schedule or (events_dir / "release_schedule.json")
    checkpoint_path = args.checkpoint or (events_dir / "checkpoint.json")
    history_path = args.history or (events_dir / "release_history.jsonl")
    incoming_dir: Path = args.incoming_dir
    profile = args.profile

    steps = load_schedule(schedule_path)
    cp = ensure_checkpoint(
        checkpoint_path=checkpoint_path,
        schedule_path=schedule_path,
        events_dir=events_dir,
        incoming_dir=incoming_dir,
        profile=profile,
        steps=steps,
    )
    paths = {
        "events_dir": events_dir,
        "schedule_path": schedule_path,
        "checkpoint_path": checkpoint_path,
        "history_path": history_path,
        "incoming_dir": incoming_dir,
    }
    return steps, cp, paths


def build_parser() -> argparse.ArgumentParser:
    root = repo_root()
    default_events = root / "data" / "batches" / "events" / "clean"
    default_incoming = root / "data" / "batches" / "incoming" / "clean"

    parser = argparse.ArgumentParser(
        description="Day 2.3: restartable replay checkpoint / watermark."
    )
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=default_events,
        help="Event batch dir with release_schedule.json",
    )
    parser.add_argument("--schedule", type=Path, default=None)
    parser.add_argument("--checkpoint", type=Path, default=None)
    parser.add_argument("--history", type=Path, default=None)
    parser.add_argument(
        "--incoming-dir",
        type=Path,
        default=default_incoming,
        help="Where accepted batch payloads are copied",
    )
    parser.add_argument("--profile", default="clean")

    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show checkpoint and next batch")
    p_status.set_defaults(func=cmd_status)

    p_next = sub.add_parser("next", help="Release next batch(es) and advance watermark")
    p_next.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of schedule steps to release (default: 1)",
    )
    p_next.add_argument(
        "--dry-run",
        action="store_true",
        help="Verify only; do not copy or advance checkpoint",
    )
    p_next.set_defaults(func=cmd_next)

    p_reset = sub.add_parser("reset", help="Set checkpoint to a release_seq")
    p_reset.add_argument(
        "--to-seq",
        type=int,
        default=0,
        help="0 = start; N = after releasing step N (default: 0)",
    )
    p_reset.add_argument(
        "--clear-incoming",
        action="store_true",
        help="Delete files in incoming-dir when resetting",
    )
    p_reset.set_defaults(func=cmd_reset)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
