"""Day 10.3 — Release the delay-spike demo through sequence 12 and confirm the incident.

Ticks the anomaly replay from the current checkpoint to the spike batch,
then checks that the stored alert and recommendation are present. A later
run does not release past the spike. The clean checkpoint stays unchanged.

The recovery check uses the Day 5 disposable-Postgres proof. It does not
fail a live demo tick.

Examples:
  python3 -m orchestration.demo_path
  python3 -m orchestration.demo_path --skip-recovery
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

import psycopg2
from psycopg2.extras import RealDictCursor

from orchestration.demo_replay import (
    CLEAN_PROFILE,
    DEFAULT_ENV,
    DEMO_PROFILE,
    SPIKE_BATCH_ID,
    SPIKE_RELEASE_SEQ,
    events_dir_for,
    incoming_dir_for,
    prepare_demo_replay,
)
from orchestration.run_once import HISTORY_NAME, PENDING_NAME, execute_run
from pipelines.replay.replay_checkpoint import load_checkpoint

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API_URL = "http://127.0.0.1:8001"
EXPECTED_SCOPES = ("overall", "shipping_mode:Standard Class")
MAX_TICKS = 8


def clean_checkpoint_bytes() -> bytes | None:
    path = events_dir_for(CLEAN_PROFILE) / "checkpoint.json"
    return path.read_bytes() if path.is_file() else None


def checkpoint_seq(events_dir: Path) -> int:
    checkpoint = load_checkpoint(events_dir / "checkpoint.json")
    if checkpoint is None:
        return 0
    return int(checkpoint["last_release_seq"])


def pending_exists(events_dir: Path) -> bool:
    return (events_dir / PENDING_NAME).is_file()


def warehouse_incident(env_file: Path) -> dict[str, Any]:
    from pipelines.gold.build_gold import parse_db_env, resolve_dsn

    env = parse_db_env(env_file)
    dsn = resolve_dsn(env, None)
    conn = psycopg2.connect(dsn, connect_timeout=20)
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT alert_id, scope, batch_id, snapshot_at,
                       baseline_rate, observed_rate
                FROM gold.business_alerts
                WHERE batch_id = %s
                ORDER BY scope, alert_id
                """,
                (SPIKE_BATCH_ID,),
            )
            alerts = [dict(row) for row in cur.fetchall()]
            alert_ids = [int(row["alert_id"]) for row in alerts]
            recommendations: list[dict[str, Any]] = []
            if alert_ids:
                cur.execute(
                    """
                    SELECT recommendation_id, alert_id, scope, status, snapshot_at
                    FROM gold.ai_recommendations
                    WHERE alert_id = ANY(%s)
                    ORDER BY recommendation_id
                    """,
                    (alert_ids,),
                )
                recommendations = [dict(row) for row in cur.fetchall()]
            cur.execute("SELECT snapshot_at FROM gold.current_snapshot")
            snapshot = cur.fetchone()
    finally:
        conn.close()
    return {
        "snapshot_at": None if snapshot is None else snapshot["snapshot_at"],
        "alerts": alerts,
        "recommendations": recommendations,
    }


def confirm_incident(incident: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    alerts = incident["alerts"]
    recommendations = incident["recommendations"]
    scopes = {str(row["scope"]) for row in alerts}
    missing = [scope for scope in EXPECTED_SCOPES if scope not in scopes]
    if missing:
        errors.append(
            "Spike alerts missing for "
            + ", ".join(missing)
            + f" on {SPIKE_BATCH_ID}."
        )
    alert_ids = {int(row["alert_id"]) for row in alerts}
    rec_alert_ids = {int(row["alert_id"]) for row in recommendations}
    missing_recs = sorted(alert_ids - rec_alert_ids)
    if missing_recs:
        errors.append(
            "Recommendations missing for alert_id "
            + ", ".join(str(item) for item in missing_recs)
            + "."
        )
    if not recommendations:
        errors.append("No recommendation is stored for the spike alerts.")
    return errors


def api_get(url: str, token: str) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def confirm_api(api_url: str, token: str) -> list[str]:
    errors: list[str] = []
    try:
        alerts = api_get(f"{api_url.rstrip('/')}/api/v1/alerts", token)
        recommendations = api_get(
            f"{api_url.rstrip('/')}/api/v1/recommendations", token
        )
        replay = api_get(f"{api_url.rstrip('/')}/api/v1/pipelines/replay", token)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return [f"API confirm failed: {exc}"]
    spike_alerts = [
        row for row in alerts.get("alerts", []) if row.get("batch_id") == SPIKE_BATCH_ID
    ]
    if not spike_alerts:
        errors.append("API alert list does not include the spike batch.")
    rec_alert_ids = {
        int(row["alert_id"]) for row in recommendations.get("recommendations", [])
    }
    missing = [
        int(row["alert_id"])
        for row in spike_alerts
        if int(row["alert_id"]) not in rec_alert_ids
    ]
    if missing:
        errors.append("API recommendation list is missing a spike alert.")
    if int(replay.get("last_release_seq") or 0) < SPIKE_RELEASE_SEQ:
        errors.append("API replay is still before the spike sequence.")
    return errors


def run_recovery_check() -> None:
    subprocess.run(
        [sys.executable, "-m", "orchestration.prove_day5"],
        cwd=ROOT,
        check=True,
    )


def tick_to_spike(
    *,
    events_dir: Path,
    incoming_dir: Path,
    env_file: Path,
    through_seq: int = SPIKE_RELEASE_SEQ,
    execute: Callable[..., dict[str, Any]] = execute_run,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    ticks = 0
    while True:
        seq = checkpoint_seq(events_dir)
        pending = pending_exists(events_dir)
        if seq >= through_seq and not pending:
            return records
        if seq > through_seq:
            raise RuntimeError(
                f"Replay is already past sequence {through_seq} "
                f"(last_release_seq={seq}). The demo path does not release further."
            )
        if ticks >= MAX_TICKS:
            raise RuntimeError(
                f"Stopped after {MAX_TICKS} ticks before reaching sequence {through_seq}."
            )
        ticks += 1
        print(
            f"[demo] tick {ticks} from sequence {seq}"
            + (" (recover pending)" if pending else ""),
            flush=True,
        )
        record = execute(
            events_dir,
            incoming_dir,
            env_file,
            history_path=events_dir / HISTORY_NAME,
        )
        records.append(record)
        if record.get("status") not in {"ok", "idle"}:
            raise RuntimeError(
                f"Tick failed with status={record.get('status')}. "
                "Rerun the same command to recover the pending batch."
            )
    return records


def run_demo_path(
    *,
    env_file: Path = DEFAULT_ENV,
    events_dir: Path | None = None,
    incoming_dir: Path | None = None,
    through_seq: int = SPIKE_RELEASE_SEQ,
    skip_recovery: bool = False,
    api_url: str | None = DEFAULT_API_URL,
    api_token: str | None = None,
    prepare: Callable[..., dict[str, Any]] = prepare_demo_replay,
    execute: Callable[..., dict[str, Any]] = execute_run,
    load_incident: Callable[[Path], dict[str, Any]] = warehouse_incident,
    recover: Callable[[], None] = run_recovery_check,
    check_api: Callable[[str, str], list[str]] = confirm_api,
) -> dict[str, Any]:
    events_dir = (events_dir or events_dir_for(DEMO_PROFILE)).resolve()
    incoming_dir = (incoming_dir or incoming_dir_for(DEMO_PROFILE)).resolve()
    env_file = env_file.resolve()
    clean_before = clean_checkpoint_bytes()

    prepared = prepare(env_file=env_file)
    records = tick_to_spike(
        events_dir=events_dir,
        incoming_dir=incoming_dir,
        env_file=env_file,
        through_seq=through_seq,
        execute=execute,
    )
    incident = load_incident(env_file)
    errors = confirm_incident(incident)
    token = api_token if api_token is not None else os.environ.get("SUPPLYCHAIN_API_TOKEN")
    api_errors: list[str] = []
    if api_url and token:
        api_errors = check_api(api_url, token)
        errors.extend(api_errors)
    elif api_url:
        print("[demo] API confirm skipped; SUPPLYCHAIN_API_TOKEN is unset.", flush=True)

    clean_after = clean_checkpoint_bytes()
    if clean_before != clean_after:
        errors.append("Clean checkpoint changed during the demo path.")

    if not skip_recovery:
        print("[demo] recovery check on disposable Postgres", flush=True)
        recover()

    checkpoint = load_checkpoint(events_dir / "checkpoint.json") or {}
    result = {
        "ok": not errors,
        "prepared": prepared,
        "ticks": len(records),
        "last_release_seq": int(checkpoint.get("last_release_seq") or 0),
        "last_batch_id": checkpoint.get("last_batch_id"),
        "spike_batch_id": SPIKE_BATCH_ID,
        "alerts": [
            {
                "alert_id": int(row["alert_id"]),
                "scope": row["scope"],
                "batch_id": row["batch_id"],
            }
            for row in incident["alerts"]
        ],
        "recommendations": [
            {
                "recommendation_id": int(row["recommendation_id"]),
                "alert_id": int(row["alert_id"]),
                "scope": row["scope"],
                "status": row["status"],
            }
            for row in incident["recommendations"]
        ],
        "errors": errors,
        "clean_checkpoint_unchanged": clean_before == clean_after,
        "recovery_checked": not skip_recovery,
    }
    if errors:
        raise RuntimeError("; ".join(errors))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--through-seq", type=int, default=SPIKE_RELEASE_SEQ)
    parser.add_argument(
        "--skip-recovery",
        action="store_true",
        help="Skip the disposable-Postgres fail/recover proof",
    )
    parser.add_argument("--api-url", default=DEFAULT_API_URL)
    parser.add_argument(
        "--skip-api",
        action="store_true",
        help="Confirm the warehouse only",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = run_demo_path(
            env_file=args.env_file,
            through_seq=args.through_seq,
            skip_recovery=args.skip_recovery,
            api_url=None if args.skip_api else args.api_url,
        )
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Demo path failed: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0
    print(f"ok={str(result['ok']).lower()}")
    print(f"ticks={result['ticks']}")
    print(f"last_release_seq={result['last_release_seq']}")
    print(f"last_batch_id={result['last_batch_id']}")
    print(f"alerts={len(result['alerts'])}")
    print(f"recommendations={len(result['recommendations'])}")
    for row in result["recommendations"]:
        print(
            f"recommendation_id={row['recommendation_id']} "
            f"scope={row['scope']} status={row['status']}"
        )
    print("clean_checkpoint_unchanged=true")
    print(
        "recovery_checked="
        + ("true" if result["recovery_checked"] else "false")
    )
    print("Decide on /decisions, then confirm the audit row.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
