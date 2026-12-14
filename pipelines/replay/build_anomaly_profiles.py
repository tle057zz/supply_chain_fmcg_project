#!/usr/bin/env python3
"""Day 2.4 — Build clean + anomaly replay profiles.

Clean profile already lives at `data/batches/events/clean/` (Day 2.2).
This script creates `data/batches/events/anomaly_delay_spike/` by copying the
clean event batches, then injecting a deterministic Standard Class late-shipping
spike into shipping-outcome batch sequence 0006 (+100 late records).

Ground-truth for evaluation is written under
`ground_truth/` and must not be used as a runtime detector feature.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_SPIKE_BATCH_SEQ = 6  # shipping_outcome sequence ..._0006
DEFAULT_FLIP_COUNT = 100
TARGET_MODE = "Standard Class"
REPLAY_PROFILE = "anomaly_delay_spike"
PAYLOAD_ENCODING = "utf-8"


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


def link_or_copy(src: Path, dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        os.link(src, dst)
        return "hardlink"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"


@dataclass
class FlipRecord:
    order_item_id: str
    order_id: str
    shipping_mode: str
    before_late_delivery_risk: str
    after_late_delivery_risk: str
    before_delivery_status: str
    after_delivery_status: str
    before_days_for_shipping_real: str
    after_days_for_shipping_real: str
    days_for_shipment_scheduled: str


def find_outcome_batch(
    manifest: dict[str, Any],
    *,
    outcome_seq: int,
) -> dict[str, Any]:
    matches = [
        b
        for b in manifest.get("batches", [])
        if b.get("event_type") == "shipping_outcome" and int(b.get("sequence", -1)) == outcome_seq
    ]
    if not matches:
        raise SystemExit(f"No shipping_outcome batch with sequence={outcome_seq:04d}")
    if len(matches) > 1:
        raise SystemExit(f"Multiple shipping_outcome batches with sequence={outcome_seq}")
    return matches[0]


def ensure_late_real_days(scheduled: str, real: str) -> str:
    """Make actual ship days exceed scheduled so the late label is consistent."""
    try:
        sched_n = int(float(scheduled))
    except ValueError:
        sched_n = 0
    try:
        real_n = int(float(real)) if real != "" else 0
    except ValueError:
        real_n = 0
    if real_n > sched_n:
        return str(real_n)
    return str(sched_n + 1)


def inject_delay_spike(
    csv_path: Path,
    *,
    flip_count: int,
) -> tuple[list[dict[str, str]], list[FlipRecord], dict[str, Any]]:
    with csv_path.open("r", encoding=PAYLOAD_ENCODING, newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]

    required = {
        "order_item_id",
        "order_id",
        "shipping_mode",
        "late_delivery_risk",
        "delivery_status",
        "days_for_shipping_real",
        "days_for_shipment_scheduled",
    }
    missing = sorted(required - set(fieldnames))
    if missing:
        raise SystemExit(f"Target batch missing columns: {missing}")

    before_late = sum(1 for r in rows if r.get("late_delivery_risk") == "1")
    before_std = [r for r in rows if r.get("shipping_mode") == TARGET_MODE]
    before_std_late = sum(1 for r in before_std if r.get("late_delivery_risk") == "1")

    eligible_idx = [
        i
        for i, r in enumerate(rows)
        if r.get("shipping_mode") == TARGET_MODE and r.get("late_delivery_risk") == "0"
    ]

    def item_key(i: int) -> tuple[int, str]:
        raw = (rows[i].get("order_item_id") or "").strip()
        try:
            return (int(raw), raw)
        except ValueError:
            return (-1, raw)

    eligible_idx.sort(key=item_key)
    if len(eligible_idx) < flip_count:
        raise SystemExit(
            f"Need {flip_count} flippable {TARGET_MODE} on-time rows; "
            f"found {len(eligible_idx)}"
        )

    flips: list[FlipRecord] = []
    for i in eligible_idx[:flip_count]:
        row = rows[i]
        before_risk = row["late_delivery_risk"]
        before_status = row["delivery_status"]
        before_real = row["days_for_shipping_real"]
        scheduled = row["days_for_shipment_scheduled"]
        after_real = ensure_late_real_days(scheduled, before_real)

        row["late_delivery_risk"] = "1"
        row["delivery_status"] = "Late delivery"
        row["days_for_shipping_real"] = after_real

        flips.append(
            FlipRecord(
                order_item_id=row.get("order_item_id", ""),
                order_id=row.get("order_id", ""),
                shipping_mode=row.get("shipping_mode", ""),
                before_late_delivery_risk=before_risk,
                after_late_delivery_risk="1",
                before_delivery_status=before_status,
                after_delivery_status="Late delivery",
                before_days_for_shipping_real=before_real,
                after_days_for_shipping_real=after_real,
                days_for_shipment_scheduled=scheduled,
            )
        )

    after_late = sum(1 for r in rows if r.get("late_delivery_risk") == "1")
    after_std = [r for r in rows if r.get("shipping_mode") == TARGET_MODE]
    after_std_late = sum(1 for r in after_std if r.get("late_delivery_risk") == "1")

    stats = {
        "row_count": len(rows),
        "flip_count": len(flips),
        "shipping_mode": TARGET_MODE,
        "before": {
            "late_records": before_late,
            "late_rate": round(before_late / len(rows), 6) if rows else None,
            "standard_class_rows": len(before_std),
            "standard_class_late": before_std_late,
            "standard_class_late_rate": (
                round(before_std_late / len(before_std), 6) if before_std else None
            ),
        },
        "after": {
            "late_records": after_late,
            "late_rate": round(after_late / len(rows), 6) if rows else None,
            "standard_class_rows": len(after_std),
            "standard_class_late": after_std_late,
            "standard_class_late_rate": (
                round(after_std_late / len(after_std), 6) if after_std else None
            ),
        },
        "delta_late_records": after_late - before_late,
        "delta_late_rate_pp": round(
            100.0 * ((after_late / len(rows)) - (before_late / len(rows))), 4
        )
        if rows
        else None,
    }
    return rows, flips, stats


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=PAYLOAD_ENCODING, newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def copy_profile_tree(src_dir: Path, dst_dir: Path, *, force: bool) -> dict[str, int]:
    if dst_dir.exists():
        existing = list(dst_dir.rglob("*"))
        if existing and not force:
            raise SystemExit(
                f"Out dir is not empty: {dst_dir}\n"
                "Re-run with --force to overwrite."
            )
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)

    counts = {"hardlink": 0, "copy": 0, "files": 0}
    for src in src_dir.rglob("*"):
        if not src.is_file():
            continue
        # Do not copy runtime checkpoint/history into the anomaly profile seed.
        if src.name in {"checkpoint.json", "release_history.jsonl"}:
            continue
        rel = src.relative_to(src_dir)
        method = link_or_copy(src, dst_dir / rel)
        counts[method] += 1
        counts["files"] += 1
    return counts


def update_sidecar(
    sidecar_path: Path,
    *,
    checksum: str,
    notes: str,
) -> dict[str, Any]:
    meta = json.loads(sidecar_path.read_text(encoding="utf-8"))
    meta["checksum"] = checksum
    meta["replay_profile"] = REPLAY_PROFILE
    meta["notes"] = notes
    atomic_write_json(sidecar_path, meta)
    return meta


def build_anomaly_profile(
    *,
    clean_dir: Path,
    out_dir: Path,
    outcome_seq: int,
    flip_count: int,
    force: bool,
) -> dict[str, Any]:
    manifest_path = clean_dir / "manifest.json"
    schedule_path = clean_dir / "release_schedule.json"
    if not manifest_path.is_file() or not schedule_path.is_file():
        raise SystemExit(
            f"Clean profile incomplete under {clean_dir}. "
            "Run Day 2.2 split first."
        )

    print(f"Copying clean profile → {out_dir}")
    copy_stats = copy_profile_tree(clean_dir, out_dir, force=force)
    print(
        f"  files={copy_stats['files']} "
        f"(hardlink={copy_stats['hardlink']}, copy={copy_stats['copy']})"
    )

    anomaly_manifest_path = out_dir / "manifest.json"
    manifest = json.loads(anomaly_manifest_path.read_text(encoding="utf-8"))
    target = find_outcome_batch(manifest, outcome_seq=outcome_seq)
    payload_rel = target["payload_file"]
    payload_path = out_dir / payload_rel
    sidecar_path = payload_path.with_suffix(".json")

    # Break hardlink before mutating so clean profile stays unchanged.
    tmp_csv = payload_path.with_suffix(".csv.anomtmp")
    shutil.copy2(payload_path, tmp_csv)
    payload_path.unlink()
    tmp_csv.rename(payload_path)

    print(
        f"Injecting delay spike into {target['batch_id']} "
        f"(flip {flip_count} {TARGET_MODE} rows) ..."
    )
    with payload_path.open("r", encoding=PAYLOAD_ENCODING, newline="") as handle:
        fieldnames = list(csv.DictReader(handle).fieldnames or [])
    rows, flips, spike_stats = inject_delay_spike(payload_path, flip_count=flip_count)
    write_csv(payload_path, fieldnames, rows)
    checksum = sha256_file(payload_path)

    notes = (
        f"Day 2.4 anomaly profile: +{flip_count} Standard Class late deliveries "
        f"injected into shipping_outcome sequence {outcome_seq:04d}."
    )
    # Sidecar may still be hardlinked to clean — replace with a fresh file.
    if sidecar_path.exists():
        meta = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar_path.unlink()
    else:
        meta = {}
    meta.update(
        {
            "batch_id": target["batch_id"],
            "source_name": target.get("source_name", "transactions"),
            "event_type": "shipping_outcome",
            "schema_version": target.get("schema_version", "bronze_shipping_outcome_event_v0"),
            "checksum": checksum,
            "row_count": len(rows),
            "event_time_start": target["event_time_start"],
            "event_time_end": target["event_time_end"],
            "ingestion_time": None,
            "replay_profile": REPLAY_PROFILE,
            "sequence": outcome_seq,
            "payload_file": payload_rel,
            "predecessor_batch_id": target.get("predecessor_batch_id"),
            "notes": notes,
        }
    )
    atomic_write_json(sidecar_path, meta)

    # Update manifest batch entry + profile metadata.
    for batch in manifest["batches"]:
        if batch.get("batch_id") == target["batch_id"]:
            batch["checksum"] = checksum
            batch["replay_profile"] = REPLAY_PROFILE
            batch["notes"] = notes
            break

    manifest["generated_at"] = utc_now()
    manifest["day2_task"] = "4_anomaly_profiles"
    manifest["replay_profile"] = REPLAY_PROFILE
    manifest["parent_profile"] = "clean"
    manifest["parent_manifest"] = str(manifest_path)
    manifest["anomaly"] = {
        "type": "delay_spike",
        "target_batch_id": target["batch_id"],
        "target_outcome_sequence": outcome_seq,
        "target_release_seq": None,
        "injection": spike_stats,
    }
    manifest["notes"] = (
        "Anomaly profile derived from clean event batches. "
        "Ground-truth flips are under ground_truth/ for evaluation only."
    )

    schedule = json.loads((out_dir / "release_schedule.json").read_text(encoding="utf-8"))
    target_release_seq = None
    for step in schedule.get("steps", []):
        if step.get("batch_id") == target["batch_id"]:
            target_release_seq = step.get("release_seq")
            break
    manifest["anomaly"]["target_release_seq"] = target_release_seq
    schedule["generated_at"] = utc_now()
    schedule["replay_profile"] = REPLAY_PROFILE
    schedule["anomaly_target_batch_id"] = target["batch_id"]
    schedule["anomaly_target_release_seq"] = target_release_seq
    schedule["rule"] = (
        schedule.get("rule", "")
        + " Anomaly profile: delay spike injected in "
        + f"{target['batch_id']} (evaluation ground truth separate)."
    )
    atomic_write_json(out_dir / "release_schedule.json", schedule)
    atomic_write_json(anomaly_manifest_path, manifest)

    gt_dir = out_dir / "ground_truth"
    gt_dir.mkdir(parents=True, exist_ok=True)
    ground_truth = {
        "generated_at": utc_now(),
        "replay_profile": REPLAY_PROFILE,
        "anomaly_type": "delay_spike",
        "target_batch_id": target["batch_id"],
        "target_outcome_sequence": outcome_seq,
        "target_release_seq": target_release_seq,
        "payload_file": payload_rel,
        "checksum_after": checksum,
        "selection_rule": (
            f"Deterministic: {TARGET_MODE} rows with late_delivery_risk=0, "
            "sorted by order_item_id, first N flipped."
        ),
        "stats": spike_stats,
        "flipped_records": [asdict(f) for f in flips],
        "usage": (
            "Evaluation / demo reference only. Do not feed into runtime "
            "anomaly detectors as a feature."
        ),
    }
    gt_path = gt_dir / f"delay_spike_outcome_{outcome_seq:04d}.json"
    atomic_write_json(gt_path, ground_truth)

    profiles_path = out_dir.parent / "profiles.json"
    profiles = {
        "generated_at": utc_now(),
        "day2_task": "4_anomaly_profiles",
        "profiles": [
            {
                "name": "clean",
                "path": str(clean_dir),
                "replay_profile": "clean",
                "description": "Unmodified order/outcome event batches from Day 2.2",
            },
            {
                "name": REPLAY_PROFILE,
                "path": str(out_dir),
                "replay_profile": REPLAY_PROFILE,
                "description": (
                    f"Clean profile + {flip_count} late Standard Class flips in "
                    f"shipping_outcome sequence {outcome_seq:04d}"
                ),
                "ground_truth": str(gt_path),
                "target_batch_id": target["batch_id"],
                "target_release_seq": target_release_seq,
            },
        ],
    }
    atomic_write_json(profiles_path, profiles)

    return {
        "out_dir": str(out_dir),
        "profiles_path": str(profiles_path),
        "ground_truth_path": str(gt_path),
        "target_batch_id": target["batch_id"],
        "target_release_seq": target_release_seq,
        "checksum": checksum,
        "copy_stats": copy_stats,
        "spike_stats": spike_stats,
    }


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="Day 2.4: build anomaly_delay_spike profile from clean events."
    )
    parser.add_argument(
        "--clean-dir",
        type=Path,
        default=root / "data" / "batches" / "events" / "clean",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=root / "data" / "batches" / "events" / "anomaly_delay_spike",
    )
    parser.add_argument(
        "--outcome-seq",
        type=int,
        default=DEFAULT_SPIKE_BATCH_SEQ,
        help="shipping_outcome sequence to spike (default: 6 → ..._0006)",
    )
    parser.add_argument(
        "--flip-count",
        type=int,
        default=DEFAULT_FLIP_COUNT,
        help="Number of Standard Class on-time rows to mark late (default: 100)",
    )
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.flip_count < 1:
        raise SystemExit("--flip-count must be >= 1")
    if args.outcome_seq < 1:
        raise SystemExit("--outcome-seq must be >= 1")

    result = build_anomaly_profile(
        clean_dir=args.clean_dir,
        out_dir=args.out_dir,
        outcome_seq=args.outcome_seq,
        flip_count=args.flip_count,
        force=args.force,
    )

    stats = result["spike_stats"]
    print()
    print(f"profile:              {REPLAY_PROFILE}")
    print(f"target_batch:         {result['target_batch_id']}")
    print(f"target_release_seq:   {result['target_release_seq']}")
    print(f"late before → after:  {stats['before']['late_records']} → {stats['after']['late_records']} (+{stats['delta_late_records']})")
    print(
        f"late rate:            {stats['before']['late_rate']:.4%} → "
        f"{stats['after']['late_rate']:.4%} "
        f"({stats['delta_late_rate_pp']:+.2f} pp)"
    )
    print(
        f"Standard Class late:  {stats['before']['standard_class_late']} → "
        f"{stats['after']['standard_class_late']}"
    )
    print(f"checksum:             {result['checksum']}")
    print(f"ground_truth:         {result['ground_truth_path']}")
    print(f"profiles_index:       {result['profiles_path']}")
    print(f"out_dir:              {result['out_dir']}")
    print()
    print("Done. Clean profile untouched. Ground truth is evaluation-only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
