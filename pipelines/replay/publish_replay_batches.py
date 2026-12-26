#!/usr/bin/env python3
"""Publish replay batch payloads into Postgres.

Reads the local event files once, then stores each batch in replay.batches
with injected = FALSE. Inject and reset then use those warehouse rows.

Examples:
  python3 pipelines/replay/publish_replay_batches.py
  python3 pipelines/replay/publish_replay_batches.py --check
  python3 pipelines/replay/publish_replay_batches.py --profile clean
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import Json, RealDictCursor

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from orchestration.demo_replay import DEMO_PROFILE, KNOWN_PROFILES, events_dir_for
from pipelines.replay.replay_checkpoint import load_schedule, sha256_file
from pipelines.replay.warehouse import (
    DEFAULT_ENV,
    apply_ddl,
    sha256_bytes,
    tables_ready,
)

DEFAULT_ENV_FILE = DEFAULT_ENV


def parse_db_env(path: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(f"Missing env file: {path}")
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip().lower()] = value.strip()
    return values


def resolve_dsn(env: dict[str, str], dsn_override: str | None) -> str:
    dsn = dsn_override or env.get("external database url") or env.get("database url")
    if not dsn:
        raise SystemExit("No External Database URL found in env file.")
    parsed = urlparse(dsn)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("sslmode", "require")
    return urlunparse(parsed._replace(query=urlencode(query)))


def redacted_host(dsn: str) -> str:
    parsed = urlparse(dsn)
    host = parsed.hostname or "?"
    db = (parsed.path or "/").lstrip("/") or "?"
    return f"{host}/{db}"


def load_local_batches(profile: str) -> list[dict[str, Any]]:
    events_dir = events_dir_for(profile)
    steps = load_schedule(events_dir / "release_schedule.json")
    rows: list[dict[str, Any]] = []
    for step in steps:
        payload_path = events_dir / step["payload_file"]
        sidecar_path = payload_path.with_suffix(".json")
        if not payload_path.is_file():
            raise SystemExit(f"Missing payload: {payload_path}")
        if not sidecar_path.is_file():
            raise SystemExit(f"Missing sidecar: {sidecar_path}")
        payload = payload_path.read_bytes()
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        checksum = sha256_file(payload_path)
        if checksum != sidecar.get("checksum"):
            raise SystemExit(
                f"Checksum mismatch for {step['batch_id']}: "
                f"sidecar={sidecar.get('checksum')} file={checksum}"
            )
        if int(sidecar.get("row_count") or -1) != int(step["row_count"]):
            raise SystemExit(f"row_count mismatch for {step['batch_id']}")
        rows.append(
            {
                "profile": profile,
                "release_seq": int(step["release_seq"]),
                "batch_id": str(step["batch_id"]),
                "event_type": str(step["event_type"]),
                "schema_version": str(sidecar.get("schema_version") or ""),
                "checksum": checksum,
                "row_count": int(step["row_count"]),
                "event_time_start": step.get("event_time_start"),
                "event_time_end": step.get("event_time_end"),
                "watermark_after": step.get("watermark_after"),
                "source_name": sidecar.get("source_name") or "transactions",
                "payload": payload,
                "sidecar": sidecar,
            }
        )
    return rows


def existing_catalog(conn, profile: str) -> dict[str, dict[str, Any]]:
    if not tables_ready(conn):
        return {}
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT batch_id, checksum, injected, release_seq, row_count
            FROM replay.batches
            WHERE profile = %s
            """,
            (profile,),
        )
        return {str(row["batch_id"]): dict(row) for row in cur.fetchall()}


def publish(conn, profile: str, rows: list[dict[str, Any]], *, replace: bool) -> dict[str, int]:
    apply_ddl(conn)
    current = existing_catalog(conn, profile)
    inserted = 0
    updated = 0
    unchanged = 0
    with conn.cursor() as cur:
        for row in rows:
            prior = current.get(row["batch_id"])
            if prior and prior["checksum"] == row["checksum"] and not replace:
                unchanged += 1
                continue
            if prior and prior["checksum"] != row["checksum"] and not replace:
                raise SystemExit(
                    f"Published checksum differs for {row['batch_id']}. "
                    "Pass --replace to overwrite the stored payload."
                )
            cur.execute(
                """
                INSERT INTO replay.batches (
                    profile, release_seq, batch_id, event_type, schema_version,
                    checksum, row_count, event_time_start, event_time_end,
                    watermark_after, source_name, payload, sidecar, injected
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, FALSE
                )
                ON CONFLICT (profile, release_seq) DO UPDATE
                SET batch_id = EXCLUDED.batch_id,
                    event_type = EXCLUDED.event_type,
                    schema_version = EXCLUDED.schema_version,
                    checksum = EXCLUDED.checksum,
                    row_count = EXCLUDED.row_count,
                    event_time_start = EXCLUDED.event_time_start,
                    event_time_end = EXCLUDED.event_time_end,
                    watermark_after = EXCLUDED.watermark_after,
                    source_name = EXCLUDED.source_name,
                    payload = EXCLUDED.payload,
                    sidecar = EXCLUDED.sidecar
                """,
                (
                    row["profile"],
                    row["release_seq"],
                    row["batch_id"],
                    row["event_type"],
                    row["schema_version"],
                    row["checksum"],
                    row["row_count"],
                    row["event_time_start"],
                    row["event_time_end"],
                    row["watermark_after"],
                    row["source_name"],
                    psycopg2.Binary(row["payload"]),
                    Json(row["sidecar"]),
                ),
            )
            if prior:
                updated += 1
            else:
                inserted += 1
        cur.execute(
            """
            INSERT INTO replay.checkpoint (
                profile, last_release_seq, last_batch_id, watermark, total_steps,
                released_count, status, updated_at, notes
            ) VALUES (%s, 0, NULL, NULL, %s, 0, 'ready', now(), %s)
            ON CONFLICT (profile) DO NOTHING
            """,
            (profile, len(rows), "Published replay catalog."),
        )
        cur.execute(
            """
            UPDATE replay.checkpoint
            SET total_steps = %s
            WHERE profile = %s
            """,
            (len(rows), profile),
        )
    conn.commit()
    return {"inserted": inserted, "updated": updated, "unchanged": unchanged}


def check_catalog(conn, profile: str, rows: list[dict[str, Any]]) -> None:
    if not tables_ready(conn):
        raise SystemExit("replay.batches is not published.")
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT release_seq, batch_id, checksum, row_count, payload, injected
            FROM replay.batches
            WHERE profile = %s
            ORDER BY release_seq
            """,
            (profile,),
        )
        stored = list(cur.fetchall())
        cur.execute(
            """
            SELECT last_release_seq, released_count, total_steps
            FROM replay.checkpoint
            WHERE profile = %s
            """,
            (profile,),
        )
        checkpoint = cur.fetchone()
        cur.execute(
            """
            SELECT count(*) FILTER (WHERE injected IS TRUE)::bigint AS injected_true,
                   count(*) FILTER (WHERE injected IS FALSE)::bigint AS injected_false
            FROM replay.batches
            WHERE profile = %s
            """,
            (profile,),
        )
        flags = cur.fetchone()
    if len(stored) != len(rows):
        raise SystemExit(
            f"Catalog has {len(stored)} batches; local schedule has {len(rows)}."
        )
    for local, remote in zip(rows, stored, strict=True):
        payload = remote["payload"]
        if isinstance(payload, memoryview):
            payload = payload.tobytes()
        payload = bytes(payload)
        if int(remote["release_seq"]) != local["release_seq"]:
            raise SystemExit(f"release_seq mismatch at {local['batch_id']}")
        if remote["batch_id"] != local["batch_id"]:
            raise SystemExit(f"batch_id mismatch at seq {local['release_seq']}")
        if remote["checksum"] != local["checksum"]:
            raise SystemExit(f"checksum mismatch for {local['batch_id']}")
        if sha256_bytes(payload) != local["checksum"]:
            raise SystemExit(f"stored payload checksum mismatch for {local['batch_id']}")
        if int(remote["row_count"]) != local["row_count"]:
            raise SystemExit(f"row_count mismatch for {local['batch_id']}")
        if remote["injected"] not in {True, False}:
            raise SystemExit(f"injected flag is not boolean for {local['batch_id']}")
    if checkpoint is None:
        raise SystemExit("replay.checkpoint is missing.")
    released = int(checkpoint["released_count"])
    if int(flags["injected_true"]) != released:
        raise SystemExit(
            "injected TRUE count does not match checkpoint released_count: "
            f"{flags['injected_true']} != {released}"
        )
    if int(flags["injected_true"]) + int(flags["injected_false"]) != len(rows):
        raise SystemExit("injected flags do not cover every stored batch.")
    print(
        f"catalog ok  profile={profile}  batches={len(rows)}  "
        f"injected_true={flags['injected_true']}  injected_false={flags['injected_false']}  "
        f"released={released}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=KNOWN_PROFILES, default=DEMO_PROFILE)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    parser.add_argument("--dsn", default=None)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Overwrite stored payloads even when the checksum is unchanged",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify stored payloads and TRUE/FALSE flags; do not write",
    )
    args = parser.parse_args()

    rows = load_local_batches(args.profile)
    env = {} if args.dsn else parse_db_env(args.env_file)
    dsn = resolve_dsn(env, args.dsn)
    print(f"Connecting to {redacted_host(dsn)}")
    print(f"Profile {args.profile}: {len(rows)} local batches")

    try:
        conn = psycopg2.connect(dsn)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc

    try:
        if args.check:
            check_catalog(conn, args.profile, rows)
            return 0
        first = publish(conn, args.profile, rows, replace=args.replace)
        print(
            f"published inserted={first['inserted']} "
            f"updated={first['updated']} unchanged={first['unchanged']}"
        )
        second = publish(conn, args.profile, rows, replace=False)
        if second["inserted"] or second["updated"]:
            raise SystemExit("Second publish changed stored batches.")
        print(
            f"second publish unchanged={second['unchanged']}"
        )
        check_catalog(conn, args.profile, rows)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
