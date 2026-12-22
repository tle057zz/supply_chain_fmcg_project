"""Day 10.1 — Point the demo replay at the delay-spike profile.

The live warehouse already holds sequences 1–7. Those batches match
`anomaly_delay_spike`. Sequence 12 is the delay-spike outcome batch.
The clean checkpoint stays where it is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

from pipelines.replay.replay_checkpoint import (
    Checkpoint,
    load_checkpoint,
    load_schedule,
    save_checkpoint,
    utc_now,
)


ROOT = Path(__file__).resolve().parents[1]
BATCHES = ROOT / "data" / "batches"
CLEAN_PROFILE = "clean"
DEMO_PROFILE = "anomaly_delay_spike"
KNOWN_PROFILES = (CLEAN_PROFILE, DEMO_PROFILE)
SPIKE_BATCH_ID = "transactions_shipping_outcome_2015-02-02_0006"
SPIKE_RELEASE_SEQ = 12
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"


def events_dir_for(profile: str) -> Path:
    if profile not in KNOWN_PROFILES:
        raise ValueError(f"Unknown replay profile: {profile}")
    return BATCHES / "events" / profile


def incoming_dir_for(profile: str) -> Path:
    if profile not in KNOWN_PROFILES:
        raise ValueError(f"Unknown replay profile: {profile}")
    return BATCHES / "incoming" / profile


def profile_from_events_dir(events_dir: Path) -> str | None:
    name = events_dir.name
    return name if name in KNOWN_PROFILES else None


def sidecar_checksum(events_dir: Path, batch_id: str) -> str:
    sidecar = events_dir / "batches" / f"{batch_id}.json"
    if not sidecar.is_file():
        raise RuntimeError(f"Missing sidecar for {batch_id}: {sidecar}")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    checksum = payload.get("checksum")
    if not checksum:
        raise RuntimeError(f"Sidecar missing checksum: {sidecar}")
    return str(checksum)


def warehouse_batches(dsn: str) -> list[dict[str, Any]]:
    conn = psycopg2.connect(dsn, connect_timeout=20)
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT batch_id, checksum, release_seq, replay_profile, status
                FROM bronze.ingest_batches
                ORDER BY release_seq NULLS LAST, batch_id
                """
            )
            return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def aligned_release_seq(
    steps: list[dict[str, Any]],
    ingested: list[dict[str, Any]],
    events_dir: Path,
) -> int:
    """Return the last warehouse sequence that matches the demo profile."""
    by_id = {str(step["batch_id"]): step for step in steps}
    if not ingested:
        return 0

    seen_seq: list[int] = []
    for row in ingested:
        batch_id = str(row["batch_id"])
        step = by_id.get(batch_id)
        if step is None:
            raise RuntimeError(
                f"Warehouse batch {batch_id} is not on the {DEMO_PROFILE} schedule."
            )
        expected = sidecar_checksum(events_dir, batch_id)
        actual = str(row["checksum"])
        if actual != expected:
            raise RuntimeError(
                f"Warehouse checksum for {batch_id} does not match {DEMO_PROFILE}: "
                f"{actual} != {expected}."
            )
        release_seq = row.get("release_seq")
        if release_seq is None:
            release_seq = step["release_seq"]
        release_seq = int(release_seq)
        if release_seq != int(step["release_seq"]):
            raise RuntimeError(
                f"Warehouse release_seq for {batch_id} is {release_seq}, "
                f"schedule has {step['release_seq']}."
            )
        seen_seq.append(release_seq)

    seen_seq.sort()
    expected_seq = list(range(1, seen_seq[-1] + 1))
    if seen_seq != expected_seq:
        raise RuntimeError(
            "Warehouse batches are not a contiguous prefix of the demo schedule: "
            f"{seen_seq}."
        )
    return seen_seq[-1]


def checkpoint_for_seq(
    *,
    profile: str,
    events_dir: Path,
    incoming_dir: Path,
    steps: list[dict[str, Any]],
    release_seq: int,
) -> Checkpoint:
    schedule_path = events_dir / "release_schedule.json"
    if release_seq == 0:
        return Checkpoint.initial(
            profile=profile,
            schedule_path=schedule_path,
            events_dir=events_dir,
            incoming_dir=incoming_dir,
            total_steps=len(steps),
        )
    step = steps[release_seq - 1]
    return Checkpoint(
        schema_version="replay_checkpoint_v0",
        profile=profile,
        schedule_path=str(schedule_path),
        events_dir=str(events_dir),
        incoming_dir=str(incoming_dir),
        last_release_seq=release_seq,
        last_batch_id=str(step["batch_id"]),
        watermark=step.get("watermark_after"),
        total_steps=len(steps),
        released_count=release_seq,
        status="ready" if release_seq < len(steps) else "complete",
        updated_at=utc_now(),
        notes=(
            "Aligned to the warehouse prefix that matches this profile. "
            "The clean checkpoint is unchanged."
        ),
    )


def prepare_demo_replay(
    *,
    env_file: Path = DEFAULT_ENV,
    dsn: str | None = None,
    force: bool = False,
    ingested: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    events_dir = events_dir_for(DEMO_PROFILE)
    incoming_dir = incoming_dir_for(DEMO_PROFILE)
    schedule_path = events_dir / "release_schedule.json"
    checkpoint_path = events_dir / "checkpoint.json"
    clean_checkpoint = events_dir_for(CLEAN_PROFILE) / "checkpoint.json"
    clean_before = (
        clean_checkpoint.read_bytes() if clean_checkpoint.is_file() else None
    )

    if not schedule_path.is_file():
        raise RuntimeError(
            f"Missing {schedule_path}. Run ./pipelines/replay/run_build_anomaly_profiles.sh first."
        )

    steps = load_schedule(schedule_path)
    spike = steps[SPIKE_RELEASE_SEQ - 1]
    if spike["batch_id"] != SPIKE_BATCH_ID:
        raise RuntimeError(
            f"Expected spike batch {SPIKE_BATCH_ID} at release_seq {SPIKE_RELEASE_SEQ}."
        )

    if ingested is None:
        if dsn is None:
            from pipelines.gold.build_gold import parse_db_env, resolve_dsn

            env = parse_db_env(env_file)
            dsn = resolve_dsn(env, None)
        ingested = warehouse_batches(dsn)

    target_seq = aligned_release_seq(steps, ingested, events_dir)
    incoming_dir.mkdir(parents=True, exist_ok=True)

    existing = load_checkpoint(checkpoint_path)
    if existing is not None:
        current_seq = int(existing["last_release_seq"])
        if current_seq == target_seq and existing.get("profile") == DEMO_PROFILE:
            action = "unchanged"
        elif not force:
            raise RuntimeError(
                f"{DEMO_PROFILE} checkpoint is at release_seq={current_seq}, "
                f"warehouse prefix is {target_seq}. Pass --force to realign."
            )
        else:
            save_checkpoint(
                checkpoint_path,
                checkpoint_for_seq(
                    profile=DEMO_PROFILE,
                    events_dir=events_dir,
                    incoming_dir=incoming_dir,
                    steps=steps,
                    release_seq=target_seq,
                ),
            )
            action = "realigned"
    else:
        save_checkpoint(
            checkpoint_path,
            checkpoint_for_seq(
                profile=DEMO_PROFILE,
                events_dir=events_dir,
                incoming_dir=incoming_dir,
                steps=steps,
                release_seq=target_seq,
            ),
        )
        action = "initialized"

    clean_after = clean_checkpoint.read_bytes() if clean_checkpoint.is_file() else None
    if clean_before != clean_after:
        raise RuntimeError("Clean checkpoint changed during demo replay prepare.")

    checkpoint = load_checkpoint(checkpoint_path) or {}
    next_step = steps[target_seq] if target_seq < len(steps) else None
    return {
        "action": action,
        "profile": DEMO_PROFILE,
        "events_dir": str(events_dir),
        "incoming_dir": str(incoming_dir),
        "last_release_seq": int(checkpoint.get("last_release_seq") or 0),
        "last_batch_id": checkpoint.get("last_batch_id"),
        "next_batch_id": None if next_step is None else next_step["batch_id"],
        "next_release_seq": None if next_step is None else next_step["release_seq"],
        "spike_batch_id": SPIKE_BATCH_ID,
        "spike_release_seq": SPIKE_RELEASE_SEQ,
        "clean_checkpoint_unchanged": True,
    }
