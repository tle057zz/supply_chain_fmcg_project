#!/usr/bin/env python3
"""Day 4.3 — Reconcile Gold KPIs vs Silver / Bronze source / catalog refs.

Gates (default --scope all):

  pipeline   Gold facts + kpi_totals match validated Silver; market×mode
             slices sum to totals. Day 4 acceptance gate for the demo path.

  catalog    bronze.order_items (Day 1 seed) matches Day1_KPI_Catalog_v0
             full-history references.

  freshness  Snapshot coherence: publish_runs, kpi_totals, kpi_by_market_mode,
             and gold.current_snapshot share one snapshot_at (UI contract).

  note       Gold totals are NOT expected to equal full-history catalog
             until all transaction batches are published through Silver.

Exit code 0 = all selected gates pass; 1 = one or more failures.

Examples:
  python3 pipelines/gold/reconcile_gold.py
  python3 pipelines/gold/reconcile_gold.py --scope pipeline
  python3 pipelines/gold/reconcile_gold.py --scope freshness
  python3 pipelines/gold/reconcile_gold.py --json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[2]
GOLD_DIR = Path(__file__).resolve().parent
DEFAULT_ENV = ROOT / "pipelines" / "ingestion" / ".db_env"

# docs/Day1_KPI_Catalog_v0.md full-history references
CATALOG_REFS = {
    "orders": 65_752,
    "units": 384_079,
    "revenue": Decimal("33054402.38"),
    "profit": Decimal("3966902.97"),
    "late_count": 98_977,
    "outcome_count": 180_519,
    "late_shipping_rate": Decimal("0.5483"),
}

REVENUE_TOL = Decimal("0.02")  # float-cast noise on Bronze text
PROFIT_TOL = Decimal("0.02")
RATE_TOL = Decimal("0.0001")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_db_env(path: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(
            f"Missing env file: {path}\n"
            "Copy Render credentials into pipelines/ingestion/.db_env "
            "(gitignored) or pass --dsn."
        )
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
        raise SystemExit(
            "No External Database URL found in .db_env. "
            "Add 'External Database URL: postgresql://...' or pass --dsn."
        )
    parsed = urlparse(dsn)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.setdefault("sslmode", "require")
    return urlunparse(parsed._replace(query=urlencode(query)))


def redacted_host(dsn: str) -> str:
    parsed = urlparse(dsn)
    host = parsed.hostname or "?"
    db = (parsed.path or "/").lstrip("/") or "?"
    return f"{host}/{db}"


def dec(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def nearly_equal(a: Decimal, b: Decimal, tol: Decimal) -> bool:
    return abs(a - b) <= tol


def check(
    name: str,
    ok: bool,
    *,
    left: Any = None,
    right: Any = None,
    detail: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {"name": name, "ok": bool(ok)}
    if left is not None:
        row["left"] = left if not isinstance(left, Decimal) else float(left)
    if right is not None:
        row["right"] = right if not isinstance(right, Decimal) else float(right)
    if detail:
        row["detail"] = detail
    return row


def fetch_silver_metrics(cur) -> dict[str, Any]:
    cur.execute(
        """
        SELECT
          count(*)::bigint AS item_rows,
          count(DISTINCT order_id)::bigint AS orders,
          coalesce(sum(order_item_quantity), 0)::bigint AS units,
          coalesce(sum(order_item_total), 0) AS revenue,
          coalesce(sum(order_profit), 0) AS profit
        FROM silver.order_events
        """
    )
    orders = dict(cur.fetchone())
    cur.execute(
        """
        SELECT
          count(*)::bigint AS outcome_count,
          count(*) FILTER (WHERE late_delivery_risk IS TRUE)::bigint AS late_count
        FROM silver.shipping_outcomes
        """
    )
    outcomes = dict(cur.fetchone())
    out = {**orders, **outcomes}
    oc = int(out["outcome_count"])
    out["late_shipping_rate"] = (
        Decimal(out["late_count"]) / Decimal(oc) if oc else Decimal("0")
    )
    return out


def fetch_gold_kpi_totals(cur) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT
          orders, units, revenue, profit,
          outcome_count, late_count, late_shipping_rate, snapshot_at,
          silver_fingerprint
        FROM gold.kpi_totals
        ORDER BY snapshot_at DESC
        LIMIT 1
        """
    )
    row = cur.fetchone()
    return dict(row) if row else None


def fetch_gold_fact_metrics(cur) -> dict[str, Any]:
    cur.execute(
        """
        SELECT
          (SELECT count(*)::bigint FROM gold.fact_order_items) AS item_rows,
          (SELECT count(*)::bigint FROM gold.fact_orders) AS orders,
          (
            SELECT coalesce(sum(order_item_quantity), 0)::bigint
            FROM gold.fact_order_items
          ) AS units,
          (
            SELECT coalesce(sum(order_item_total), 0)
            FROM gold.fact_order_items
          ) AS revenue,
          (
            SELECT coalesce(sum(order_profit), 0)
            FROM gold.fact_order_items
          ) AS profit,
          (SELECT count(*)::bigint FROM gold.fact_shipping_outcomes)
            AS outcome_count,
          (
            SELECT count(*)::bigint FROM gold.fact_shipping_outcomes
            WHERE late_delivery_risk IS TRUE
          ) AS late_count
        """
    )
    return dict(cur.fetchone())


def fetch_slice_sums(cur) -> dict[str, Any]:
    cur.execute(
        """
        SELECT
          coalesce(sum(orders), 0)::bigint AS orders,
          coalesce(sum(units), 0)::bigint AS units,
          coalesce(sum(revenue), 0) AS revenue,
          coalesce(sum(profit), 0) AS profit,
          coalesce(sum(outcome_count), 0)::bigint AS outcome_count,
          coalesce(sum(late_count), 0)::bigint AS late_count,
          count(*)::bigint AS slice_rows
        FROM gold.kpi_by_market_mode
        """
    )
    return dict(cur.fetchone())


def fetch_bronze_catalog_metrics(cur) -> dict[str, Any] | None:
    cur.execute("SELECT to_regclass('bronze.order_items') AS t")
    if cur.fetchone()["t"] is None:
        return None
    cur.execute(
        """
        SELECT
          count(*)::bigint AS outcome_count,
          count(DISTINCT order_id::bigint)::bigint AS orders,
          coalesce(sum(order_item_quantity::numeric), 0) AS units,
          coalesce(sum(order_item_total::numeric), 0) AS revenue,
          coalesce(sum(order_profit_per_order::numeric), 0) AS profit,
          count(*) FILTER (WHERE late_delivery_risk = '1')::bigint AS late_count
        FROM bronze.order_items
        """
    )
    row = dict(cur.fetchone())
    oc = int(row["outcome_count"])
    row["late_shipping_rate"] = (
        Decimal(row["late_count"]) / Decimal(oc) if oc else Decimal("0")
    )
    row["units"] = int(row["units"])
    return row


def reconcile_pipeline(cur) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    silver = fetch_silver_metrics(cur)
    gold_kpi = fetch_gold_kpi_totals(cur)
    gold_facts = fetch_gold_fact_metrics(cur)
    slices = fetch_slice_sums(cur)

    meta = {
        "silver": {
            k: (float(v) if isinstance(v, Decimal) else v) for k, v in silver.items()
        },
        "gold_kpi_totals": None,
        "gold_facts": {
            k: (float(v) if isinstance(v, Decimal) else v)
            for k, v in gold_facts.items()
        },
        "slice_sums": {
            k: (float(v) if isinstance(v, Decimal) else v) for k, v in slices.items()
        },
    }

    checks.append(
        check(
            "gold.kpi_totals exists",
            gold_kpi is not None,
            detail="run ./pipelines/gold/run_build_gold.sh first",
        )
    )
    if gold_kpi is None:
        return checks, meta

    meta["gold_kpi_totals"] = {
        k: (float(v) if isinstance(v, Decimal) else (v.isoformat() if hasattr(v, "isoformat") else v))
        for k, v in gold_kpi.items()
    }

    # Facts ↔ Silver
    for key, label in (
        ("item_rows", "fact_order_items rows == silver.order_events"),
        ("orders", "fact_orders == silver distinct orders"),
        ("units", "fact item units == silver units"),
        ("outcome_count", "fact_shipping_outcomes == silver outcomes"),
        ("late_count", "fact late_count == silver late_count"),
    ):
        checks.append(
            check(
                label,
                gold_facts[key] == silver[key],
                left=gold_facts[key],
                right=silver[key],
            )
        )

    checks.append(
        check(
            "fact revenue == silver revenue",
            nearly_equal(dec(gold_facts["revenue"]), dec(silver["revenue"]), REVENUE_TOL),
            left=dec(gold_facts["revenue"]),
            right=dec(silver["revenue"]),
        )
    )
    checks.append(
        check(
            "fact profit == silver profit",
            nearly_equal(dec(gold_facts["profit"]), dec(silver["profit"]), PROFIT_TOL),
            left=dec(gold_facts["profit"]),
            right=dec(silver["profit"]),
        )
    )

    # KPI totals ↔ Silver (item-grain commercial measures)
    for key, label in (
        ("orders", "kpi_totals.orders == silver orders"),
        ("units", "kpi_totals.units == silver units"),
        ("outcome_count", "kpi_totals.outcomes == silver outcomes"),
        ("late_count", "kpi_totals.late == silver late"),
    ):
        checks.append(
            check(
                label,
                int(gold_kpi[key]) == int(silver[key]),
                left=int(gold_kpi[key]),
                right=int(silver[key]),
            )
        )

    checks.append(
        check(
            "kpi_totals.revenue == silver revenue",
            nearly_equal(dec(gold_kpi["revenue"]), dec(silver["revenue"]), REVENUE_TOL),
            left=dec(gold_kpi["revenue"]),
            right=dec(silver["revenue"]),
        )
    )
    checks.append(
        check(
            "kpi_totals.profit == silver profit",
            nearly_equal(dec(gold_kpi["profit"]), dec(silver["profit"]), PROFIT_TOL),
            left=dec(gold_kpi["profit"]),
            right=dec(silver["profit"]),
        )
    )
    checks.append(
        check(
            "kpi_totals.late_rate == silver late_rate",
            nearly_equal(
                dec(gold_kpi["late_shipping_rate"]),
                dec(silver["late_shipping_rate"]),
                RATE_TOL,
            ),
            left=dec(gold_kpi["late_shipping_rate"]),
            right=dec(silver["late_shipping_rate"]),
        )
    )

    # Slice additive consistency ↔ totals
    for key, label, tol in (
        ("orders", "slice orders sum == kpi_totals.orders", Decimal("0")),
        ("units", "slice units sum == kpi_totals.units", Decimal("0")),
        ("outcome_count", "slice outcomes sum == kpi_totals.outcomes", Decimal("0")),
        ("late_count", "slice late sum == kpi_totals.late", Decimal("0")),
        ("revenue", "slice revenue sum == kpi_totals.revenue", REVENUE_TOL),
        ("profit", "slice profit sum == kpi_totals.profit", PROFIT_TOL),
    ):
        left = dec(slices[key])
        right = dec(gold_kpi[key])
        checks.append(
            check(
                label,
                nearly_equal(left, right, tol),
                left=left,
                right=right,
            )
        )

    checks.append(
        check(
            "kpi_by_market_mode has slices",
            int(slices["slice_rows"]) > 0,
            left=int(slices["slice_rows"]),
            right=1,
        )
    )

    # Documented expectation: demo Gold ≠ full-history catalog until all batches land.
    gold_orders = int(gold_kpi["orders"])
    full_history = gold_orders == CATALOG_REFS["orders"]
    checks.append(
        {
            "name": "scope note: Gold vs full-history catalog orders",
            "ok": True,
            "informational": True,
            "left": gold_orders,
            "right": CATALOG_REFS["orders"],
            "detail": (
                "Gold already at full-history order count"
                if full_history
                else "expected: demo batches only until all Silver batches publish"
            ),
        }
    )

    return checks, meta


def reconcile_freshness(cur) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    meta: dict[str, Any] = {"current_snapshot": None}

    cur.execute(
        """
        SELECT to_regclass('gold.current_snapshot') AS view_reg
        """
    )
    view_ok = cur.fetchone()["view_reg"] is not None
    checks.append(
        check(
            "gold.current_snapshot view exists",
            view_ok,
            detail="apply pipelines/gold/003_gold_snapshot.sql via build_gold",
        )
    )
    if not view_ok:
        return checks, meta

    cur.execute("SELECT * FROM gold.current_snapshot")
    current = cur.fetchone()
    checks.append(
        check(
            "gold.current_snapshot has one current row",
            current is not None,
            detail="run ./pipelines/gold/run_build_gold.sh",
        )
    )
    if current is None:
        return checks, meta

    current_d = dict(current)
    meta["current_snapshot"] = {
        k: (
            v.isoformat()
            if hasattr(v, "isoformat")
            else (float(v) if isinstance(v, Decimal) else v)
        )
        for k, v in current_d.items()
    }
    snap = current_d["snapshot_at"]

    cur.execute(
        """
        SELECT snapshot_at, silver_fingerprint
        FROM gold.kpi_totals
        ORDER BY snapshot_at DESC
        LIMIT 1
        """
    )
    kpi = cur.fetchone()
    checks.append(
        check(
            "kpi_totals.snapshot_at == current_snapshot.snapshot_at",
            kpi is not None and kpi["snapshot_at"] == snap,
            left=kpi["snapshot_at"].isoformat() if kpi else None,
            right=snap.isoformat() if hasattr(snap, "isoformat") else str(snap),
        )
    )
    checks.append(
        check(
            "kpi_totals.fingerprint == current_snapshot.fingerprint",
            kpi is not None
            and kpi["silver_fingerprint"] == current_d["silver_fingerprint"],
            left=kpi["silver_fingerprint"][:12] + "…" if kpi else None,
            right=current_d["silver_fingerprint"][:12] + "…",
        )
    )

    cur.execute(
        """
        SELECT
          count(*)::bigint AS n,
          count(DISTINCT snapshot_at)::bigint AS distinct_snaps,
          min(snapshot_at) AS min_snap,
          max(snapshot_at) AS max_snap
        FROM gold.kpi_by_market_mode
        """
    )
    slices = dict(cur.fetchone())
    checks.append(
        check(
            "kpi_by_market_mode has rows",
            int(slices["n"]) > 0,
            left=int(slices["n"]),
            right=1,
        )
    )
    checks.append(
        check(
            "kpi_by_market_mode has exactly one snapshot_at",
            int(slices["distinct_snaps"]) == 1,
            left=int(slices["distinct_snaps"]),
            right=1,
        )
    )
    checks.append(
        check(
            "kpi_by_market_mode.snapshot_at == current_snapshot",
            slices["max_snap"] == snap and slices["min_snap"] == snap,
            left=slices["max_snap"].isoformat() if slices["max_snap"] else None,
            right=snap.isoformat() if hasattr(snap, "isoformat") else str(snap),
        )
    )
    checks.append(
        check(
            "current_snapshot.market_mode_slices == slice row count",
            int(current_d["market_mode_slices"]) == int(slices["n"]),
            left=int(current_d["market_mode_slices"]),
            right=int(slices["n"]),
        )
    )

    cur.execute(
        """
        SELECT snapshot_at
        FROM gold.publish_runs
        WHERE silver_fingerprint = %s
        """,
        (current_d["silver_fingerprint"],),
    )
    pr = cur.fetchone()
    checks.append(
        check(
            "publish_runs.snapshot_at == current_snapshot for fingerprint",
            pr is not None and pr["snapshot_at"] == snap,
            left=pr["snapshot_at"].isoformat() if pr else None,
            right=snap.isoformat() if hasattr(snap, "isoformat") else str(snap),
        )
    )

    return checks, meta


def reconcile_catalog(cur) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    bronze = fetch_bronze_catalog_metrics(cur)
    meta: dict[str, Any] = {"bronze_order_items": None, "catalog_refs": {
        k: (float(v) if isinstance(v, Decimal) else v) for k, v in CATALOG_REFS.items()
    }}

    checks.append(
        check(
            "bronze.order_items exists (Day 1 seed)",
            bronze is not None,
            detail="run python3 pipelines/ingestion/load_bronze_render.py",
        )
    )
    if bronze is None:
        return checks, meta

    meta["bronze_order_items"] = {
        k: (float(v) if isinstance(v, Decimal) else v) for k, v in bronze.items()
    }

    checks.append(
        check(
            "bronze orders == catalog 65,752",
            int(bronze["orders"]) == CATALOG_REFS["orders"],
            left=int(bronze["orders"]),
            right=CATALOG_REFS["orders"],
        )
    )
    checks.append(
        check(
            "bronze units == catalog 384,079",
            int(bronze["units"]) == CATALOG_REFS["units"],
            left=int(bronze["units"]),
            right=CATALOG_REFS["units"],
        )
    )
    checks.append(
        check(
            "bronze revenue ~= catalog 33,054,402.38",
            nearly_equal(dec(bronze["revenue"]), CATALOG_REFS["revenue"], REVENUE_TOL),
            left=dec(bronze["revenue"]),
            right=CATALOG_REFS["revenue"],
        )
    )
    checks.append(
        check(
            "bronze profit ~= catalog 3,966,902.97",
            nearly_equal(dec(bronze["profit"]), CATALOG_REFS["profit"], PROFIT_TOL),
            left=dec(bronze["profit"]),
            right=CATALOG_REFS["profit"],
        )
    )
    checks.append(
        check(
            "bronze late_count == catalog 98,977",
            int(bronze["late_count"]) == CATALOG_REFS["late_count"],
            left=int(bronze["late_count"]),
            right=CATALOG_REFS["late_count"],
        )
    )
    checks.append(
        check(
            "bronze row_count == catalog 180,519",
            int(bronze["outcome_count"]) == CATALOG_REFS["outcome_count"],
            left=int(bronze["outcome_count"]),
            right=CATALOG_REFS["outcome_count"],
        )
    )
    checks.append(
        check(
            "bronze late_rate ~= catalog 0.5483",
            nearly_equal(
                dec(bronze["late_shipping_rate"]),
                CATALOG_REFS["late_shipping_rate"],
                RATE_TOL,
            ),
            left=dec(bronze["late_shipping_rate"]),
            right=CATALOG_REFS["late_shipping_rate"],
        )
    )
    return checks, meta


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scope",
        choices=("all", "pipeline", "catalog", "freshness"),
        default="all",
        help="Which reconcile gates to run (default: all)",
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()

    env = parse_db_env(args.env_file)
    dsn = resolve_dsn(env, args.dsn)
    if not args.json:
        print(f"Connecting to {redacted_host(dsn)}")

    try:
        conn = psycopg2.connect(dsn)
    except psycopg2.OperationalError as exc:
        raise SystemExit(f"Connection failed: {exc}") from exc

    report: dict[str, Any] = {
        "task": "4.3",
        "title": "Reconcile Gold vs Silver/source",
        "built_at": utc_now_iso(),
        "scope": args.scope,
        "gates": {},
        "all_ok": True,
    }

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if args.scope in ("all", "pipeline"):
                checks, meta = reconcile_pipeline(cur)
                hard = [c for c in checks if not c.get("informational")]
                ok = all(c["ok"] for c in hard)
                report["gates"]["pipeline"] = {
                    "ok": ok,
                    "checks": checks,
                    "metrics": meta,
                }
                report["all_ok"] = report["all_ok"] and ok

            if args.scope in ("all", "catalog"):
                checks, meta = reconcile_catalog(cur)
                ok = all(c["ok"] for c in checks)
                report["gates"]["catalog"] = {
                    "ok": ok,
                    "checks": checks,
                    "metrics": meta,
                }
                report["all_ok"] = report["all_ok"] and ok

            if args.scope in ("all", "freshness"):
                checks, meta = reconcile_freshness(cur)
                ok = all(c["ok"] for c in checks)
                report["gates"]["freshness"] = {
                    "ok": ok,
                    "checks": checks,
                    "metrics": meta,
                }
                report["all_ok"] = report["all_ok"] and ok
    finally:
        conn.close()

    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        _print_report(report)

    return 0 if report["all_ok"] else 1


def _print_report(report: dict[str, Any]) -> None:
    print(f"\nDay 4.3/4.4 reconcile  scope={report['scope']}  at={report['built_at']}")
    for gate_name, gate in report["gates"].items():
        status = "PASS" if gate["ok"] else "FAIL"
        print(f"\n=== gate: {gate_name} → {status} ===")
        for c in gate["checks"]:
            tag = "OK  " if c["ok"] else "FAIL"
            if c.get("informational"):
                tag = "NOTE"
            line = f"  {tag}  {c['name']}"
            if "left" in c and "right" in c:
                line += f"  (left={c['left']} right={c['right']})"
            if c.get("detail"):
                line += f"  — {c['detail']}"
            print(line)

        if gate_name == "pipeline" and gate["metrics"].get("gold_kpi_totals"):
            g = gate["metrics"]["gold_kpi_totals"]
            print(
                "  KPI snapshot: "
                f"orders={g['orders']:,}  units={g['units']:,}  "
                f"revenue={g['revenue']:,.2f}  profit={g['profit']:,.2f}  "
                f"late_rate={g['late_shipping_rate']:.4f}"
            )
        if gate_name == "freshness" and gate["metrics"].get("current_snapshot"):
            cs = gate["metrics"]["current_snapshot"]
            print(
                "  UI freshness: "
                f"snapshot_at={cs['snapshot_at']}  "
                f"run_id={cs['run_id']}  "
                f"orders={cs['orders']:,}"
            )

    print(
        f"\nOverall: {'PASS' if report['all_ok'] else 'FAIL'} "
        f"({sum(1 for g in report['gates'].values() if g['ok'])}"
        f"/{len(report['gates'])} gates)"
    )


if __name__ == "__main__":
    sys.exit(main())
