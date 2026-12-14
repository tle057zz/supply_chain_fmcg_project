#!/usr/bin/env python3
"""Profile data/original CSVs and write Day 1 source-profile artifacts.

Outputs (under repo root by default):
  - reports/source_profile.json
  - docs/Day1_Source_Profile.md
  - updates the profile section in reports/01-project-introduction-and-data-source.html

Does not modify files under data/original/.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

DATE_FMTS = (
    "%m/%d/%Y %H:%M",
    "%m/%d/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
)

PROFILE_START = "<!-- PROFILE_START -->"
PROFILE_END = "<!-- PROFILE_END -->"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def try_parse_date(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in DATE_FMTS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def looks_masked(value: str) -> bool:
    text = (value or "").strip()
    return bool(text) and set(text) <= set("X*")


def is_email_like(value: str) -> bool:
    return "@" in (value or "")


def format_int(n: int) -> str:
    return f"{n:,}"


def profile_file(
    path: Path,
    *,
    encoding: str,
    key_candidates: list[str],
    date_cols: list[str],
    pii_cols: list[str],
    dist_cols: list[str] | None = None,
) -> dict[str, Any]:
    size_bytes = path.stat().st_size
    with path.open("r", encoding=encoding, newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        nulls: Counter[str] = Counter()
        nonempty: Counter[str] = Counter()
        uniques: dict[str, set[str]] = {c: set() for c in key_candidates if c in columns}
        date_stats = {
            c: {"min": None, "max": None, "parsed": 0, "fail": 0, "blank": 0}
            for c in date_cols
            if c in columns
        }
        pii_top: dict[str, Counter[str]] = {c: Counter() for c in pii_cols if c in columns}
        pii_masked: Counter[str] = Counter()
        pii_emailish: Counter[str] = Counter()
        distributions: dict[str, Counter[str]] = {
            c: Counter() for c in (dist_cols or []) if c in columns
        }
        examples: dict[str, list[str]] = defaultdict(list)
        rows = 0

        for row in reader:
            rows += 1
            for col in columns:
                raw = row.get(col)
                value = "" if raw is None else str(raw).strip()
                if value == "":
                    nulls[col] += 1
                    continue
                nonempty[col] += 1
                if col in uniques:
                    uniques[col].add(value)
                if len(examples[col]) < 3:
                    examples[col].append(value[:120])
                if col in distributions:
                    distributions[col][value] += 1
                if col in pii_top:
                    pii_top[col][value] += 1
                    if looks_masked(value):
                        pii_masked[col] += 1
                    if is_email_like(value):
                        pii_emailish[col] += 1

            for col, stats in date_stats.items():
                value = (row.get(col) or "").strip()
                if not value:
                    stats["blank"] += 1
                    continue
                parsed = try_parse_date(value)
                if parsed is None:
                    stats["fail"] += 1
                    continue
                stats["parsed"] += 1
                if stats["min"] is None or parsed < stats["min"]:
                    stats["min"] = parsed
                if stats["max"] is None or parsed > stats["max"]:
                    stats["max"] = parsed

    blank_cols = [
        {
            "column": col,
            "blank_count": count,
            "blank_pct": round(100.0 * count / rows, 4) if rows else 0.0,
        }
        for col, count in nulls.most_common()
        if count > 0
    ]

    keys = []
    for col in key_candidates:
        if col not in columns:
            keys.append({"column": col, "present": False})
            continue
        distinct = len(uniques[col])
        keys.append(
            {
                "column": col,
                "present": True,
                "distinct": distinct,
                "distinct_pct": round(100.0 * distinct / rows, 4) if rows else 0.0,
                "nulls": nulls[col],
                "unique": distinct == rows and rows > 0,
            }
        )

    dates = []
    for col in date_cols:
        if col not in date_stats:
            dates.append({"column": col, "present": False})
            continue
        stats = date_stats[col]
        dates.append(
            {
                "column": col,
                "present": True,
                "parsed": stats["parsed"],
                "fail": stats["fail"],
                "blank": stats["blank"],
                "min": stats["min"].isoformat(sep=" ") if stats["min"] else None,
                "max": stats["max"].isoformat(sep=" ") if stats["max"] else None,
                "format_observed": "M/D/YYYY H:MM",
            }
        )

    # Columns whose raw values must not appear in shareable profile artifacts.
    pii_value_redact = {
        "Customer Fname",
        "Customer Lname",
        "Customer Street",
        "Customer Zipcode",
        "Customer City",
        "Customer State",
        "Latitude",
        "Longitude",
        "ip",
    }

    pii = []
    for col in pii_cols:
        if col not in columns:
            pii.append({"column": col, "present": False})
            continue
        fully_masked = pii_masked[col] == nonempty[col] and nonempty[col] > 0
        if col in pii_value_redact and not fully_masked:
            top = [{"value": "[redacted]", "count": count} for _, count in pii_top[col].most_common(5)]
        else:
            top = [{"value": value, "count": count} for value, count in pii_top[col].most_common(5)]
        pii.append(
            {
                "column": col,
                "present": True,
                "nonempty": nonempty[col],
                "masked_count": pii_masked[col],
                "email_like_count": pii_emailish[col],
                "fully_masked": fully_masked,
                "top_values": top,
            }
        )

    dist_out = {
        col: [{"value": value, "count": count} for value, count in counter.most_common()]
        for col, counter in distributions.items()
    }

    safe_examples: dict[str, list[str]] = {}
    for col in columns[:15]:
        if col in pii_value_redact:
            safe_examples[col] = ["[redacted]"] * len(examples[col])
        else:
            safe_examples[col] = examples[col]

    return {
        "file": path.name,
        "path": str(path.as_posix()),
        "encoding": encoding,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "size_label": (
            f"{round(size_bytes / 1024, 1)} KB"
            if size_bytes < 1024 * 1024
            else f"{round(size_bytes / (1024 * 1024), 2)} MB"
        ),
        "row_count": rows,
        "column_count": len(columns),
        "columns": columns,
        "blank_columns": blank_cols,
        "keys": keys,
        "dates": dates,
        "pii": pii,
        "distributions": dist_out,
        "examples": safe_examples,
    }


def equality_checks(path: Path, encoding: str, pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    totals = {f"{a}=={b}": 0 for a, b in pairs}
    rows = 0
    with path.open("r", encoding=encoding, newline="") as handle:
        for row in csv.DictReader(handle):
            rows += 1
            for left, right in pairs:
                if row.get(left) == row.get(right):
                    totals[f"{left}=={right}"] += 1
    return [
        {"pair": key, "equal_rows": equal, "row_count": rows, "all_equal": equal == rows}
        for key, equal in totals.items()
    ]


def product_overlap(txn_path: Path, log_path: Path) -> dict[str, Any]:
    txn_products: set[str] = set()
    with txn_path.open("r", encoding="latin-1", newline="") as handle:
        for row in csv.DictReader(handle):
            txn_products.add((row.get("Product Name") or "").strip())

    log_products: set[str] = set()
    with log_path.open("r", encoding="latin-1", newline="") as handle:
        for row in csv.DictReader(handle):
            log_products.add((row.get("Product") or "").strip())

    overlap = txn_products & log_products
    return {
        "txn_product_count": len(txn_products),
        "log_product_count": len(log_products),
        "overlap_count": len(overlap),
        "log_only_sample": sorted(log_products - txn_products)[:5],
        "txn_only_sample": sorted(txn_products - log_products)[:5],
    }


def dictionary_field_diff(dict_path: Path, txn_columns: list[str]) -> dict[str, Any]:
    fields: list[str] = []
    with dict_path.open("r", encoding="latin-1", newline="") as handle:
        for row in csv.DictReader(handle):
            fields.append((row.get("FIELDS") or "").strip())
    field_set = set(fields)
    txn_set = {c.strip() for c in txn_columns}
    return {
        "dictionary_fields": len(fields),
        "in_txn_not_dict": sorted(txn_set - field_set),
        "in_dict_not_txn": sorted(field_set - txn_set),
    }


def order_grain_stats(path: Path, encoding: str) -> dict[str, Any]:
    items_per_order: Counter[str] = Counter()
    with path.open("r", encoding=encoding, newline="") as handle:
        for row in csv.DictReader(handle):
            items_per_order[row["Order Id"]] += 1
    multi = sum(1 for count in items_per_order.values() if count > 1)
    return {
        "distinct_orders": len(items_per_order),
        "orders_with_multiple_items": multi,
        "items_per_order_top": [
            {"items": items, "order_count": count}
            for items, count in Counter(items_per_order.values()).most_common(8)
        ],
    }


def build_profile(data_dir: Path) -> dict[str, Any]:
    txn_path = data_dir / "DataCoSupplyChainDataset.csv"
    dict_path = data_dir / "DescriptionDataCoSupplyChain.csv"
    logs_path = data_dir / "tokenized_access_logs.csv"

    transactions = profile_file(
        txn_path,
        encoding="latin-1",
        key_candidates=[
            "Order Id",
            "Order Item Id",
            "Customer Id",
            "Order Customer Id",
            "Product Card Id",
            "Order Item Cardprod Id",
            "Category Id",
            "Department Id",
            "Product Category Id",
        ],
        date_cols=["order date (DateOrders)", "shipping date (DateOrders)"],
        pii_cols=[
            "Customer Email",
            "Customer Fname",
            "Customer Lname",
            "Customer Password",
            "Customer Street",
            "Customer City",
            "Customer State",
            "Customer Zipcode",
            "Customer Country",
            "Latitude",
            "Longitude",
        ],
        dist_cols=["Delivery Status", "Late_delivery_risk", "Shipping Mode", "Market", "Type"],
    )
    dictionary = profile_file(
        dict_path,
        encoding="latin-1",
        key_candidates=["FIELDS"],
        date_cols=[],
        pii_cols=[],
    )
    access_logs = profile_file(
        logs_path,
        encoding="latin-1",
        key_candidates=["Product", "Category", "ip", "url"],
        date_cols=["Date"],
        pii_cols=["ip"],
    )

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_dir": str(data_dir.as_posix()),
        "files": {
            "transactions": transactions,
            "dictionary": dictionary,
            "access_logs": access_logs,
        },
        "transaction_extras": {
            "equality_checks": equality_checks(
                txn_path,
                "latin-1",
                [
                    ("Customer Id", "Order Customer Id"),
                    ("Product Card Id", "Order Item Cardprod Id"),
                    ("Category Id", "Product Category Id"),
                ],
            ),
            "order_grain": order_grain_stats(txn_path, "latin-1"),
            "dictionary_alignment": dictionary_field_diff(dict_path, transactions["columns"]),
            "product_overlap_with_logs": product_overlap(txn_path, logs_path),
        },
    }


def render_markdown(profile: dict[str, Any]) -> str:
    txn = profile["files"]["transactions"]
    logs = profile["files"]["access_logs"]
    dictionary = profile["files"]["dictionary"]
    extras = profile["transaction_extras"]
    grain = extras["order_grain"]
    align = extras["dictionary_alignment"]
    overlap = extras["product_overlap_with_logs"]

    lines = [
        "# Day 1 — Source CSV Profile",
        "",
        f"Generated at `{profile['generated_at']}` by `pipelines/profiling/profile_sources.py`.",
        "Verified against files in `data/original/` (encoding: Latin-1). Do not modify those files.",
        "",
        "| File | Size | Rows | Columns | Role |",
        "|---|---|---|---|---|",
        f"| `{txn['file']}` | {txn['size_label']} | {format_int(txn['row_count'])} | {txn['column_count']} | Order-item transactions + shipping outcomes |",
        f"| `{logs['file']}` | {logs['size_label']} | {format_int(logs['row_count'])} | {logs['column_count']} | Website browsing / demand signal |",
        f"| `{dictionary['file']}` | {dictionary['size_label']} | {format_int(dictionary['row_count'])} | {dictionary['column_count']} | Data dictionary |",
        "",
        "---",
        "",
        "## 1. Transactions",
        "",
        "### Counts",
        "",
        f"- **{format_int(txn['row_count'])}** item-level rows; **{txn['column_count']}** columns.",
        f"- Grain is **order item**, not order: **{format_int(grain['distinct_orders'])}** distinct `Order Id`.",
        f"- **{format_int(grain['orders_with_multiple_items'])}** orders have more than one item.",
        "- Blank/null notables:",
    ]
    for blank in txn["blank_columns"]:
        lines.append(
            f"  - `{blank['column']}`: {format_int(blank['blank_count'])} ({blank['blank_pct']:.2f}%)"
        )

    lines.extend(["", "### Dates", "", "| Column | Parsed | Fail | Min | Max |", "|---|---|---|---|---|"])
    for date in txn["dates"]:
        if not date.get("present"):
            continue
        lines.append(
            f"| `{date['column']}` | {format_int(date['parsed'])} | {format_int(date['fail'])} | "
            f"{date['min'] or '—'} | {date['max'] or '—'} |"
        )

    lines.extend(["", "### Keys", "", "| Field | Distinct | Notes |", "|---|---|---|"])
    key_notes = {
        "Order Item Id": "Natural primary key for source rows",
        "Order Id": "Order grain; use for distinct-order KPIs",
        "Customer Id": "Customer dimension",
        "Order Customer Id": "Matches Customer Id",
        "Product Card Id": "Product dimension",
        "Order Item Cardprod Id": "Matches Product Card Id",
        "Category Id": "Category dimension",
        "Department Id": "Department dimension",
        "Product Category Id": "Matches Category Id",
    }
    for key in txn["keys"]:
        if not key.get("present"):
            continue
        note = key_notes.get(key["column"], "")
        if key.get("unique"):
            note = note or "Unique"
        lines.append(
            f"| `{key['column']}` | {format_int(key['distinct'])} ({key['distinct_pct']:.2f}%) | {note} |"
        )

    lines.extend(["", "### Distributions", ""])
    for col, values in txn["distributions"].items():
        pretty = " · ".join(f"{item['value']} {format_int(item['count'])}" for item in values[:6])
        lines.append(f"- **{col}:** {pretty}")

    lines.extend(
        [
            "",
            "### Dictionary alignment",
            "",
            f"- Dictionary fields: **{align['dictionary_fields']}**; transaction columns: **{txn['column_count']}**.",
            f"- In txn but not dict: {', '.join(f'`{c}`' for c in align['in_txn_not_dict']) or 'none'}.",
            f"- In dict but not txn: {', '.join(f'`{c}`' for c in align['in_dict_not_txn']) or 'none'}.",
            "",
            "### PII notes",
            "",
            "| Column | Status |",
            "|---|---|",
        ]
    )
    for item in txn["pii"]:
        if not item.get("present"):
            continue
        if item["fully_masked"]:
            status = "Fully masked"
        elif item["column"] == "Latitude" or item["column"] == "Longitude":
            status = "Precise coordinates (location PII)"
        elif item["column"] in {"Customer Fname", "Customer Lname", "Customer Street", "Customer Zipcode"}:
            status = "PII present — exclude from shareable fixtures"
        else:
            status = "Present"
        lines.append(f"| `{item['column']}` | {status} |")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Access logs",
            "",
            f"- **{format_int(logs['row_count'])}** rows; **{logs['column_count']}** columns.",
            f"- Distinct: "
            + " · ".join(
                f"{format_int(k['distinct'])} `{k['column']}`"
                for k in logs["keys"]
                if k.get("present")
            )
            + ".",
            "",
            "### Dates",
            "",
            "| Column | Parsed | Fail | Min | Max |",
            "|---|---|---|---|---|",
        ]
    )
    for date in logs["dates"]:
        if not date.get("present"):
            continue
        lines.append(
            f"| `{date['column']}` | {format_int(date['parsed'])} | {format_int(date['fail'])} | "
            f"{date['min'] or '—'} | {date['max'] or '—'} |"
        )

    lines.extend(
        [
            "",
            "### PII",
            "",
            "- `ip`: real IPv4 values — anonymize/hash/drop for public demos.",
            "",
            "### Product overlap with transactions",
            "",
            f"- Txn products: {overlap['txn_product_count']} · Log products: {overlap['log_product_count']} · "
            f"Overlap: **{overlap['overlap_count']}**.",
            "",
            "---",
            "",
            "## 3. Data dictionary",
            "",
            f"- **{format_int(dictionary['row_count'])}** rows · columns `FIELDS`, `DESCRIPTION`.",
            "- `FIELDS` is unique.",
            "- No PII; documentation only.",
            "",
            "---",
            "",
            "## Implications",
            "",
            "1. Bronze grain for transactions = order item (`Order Item Id`); order KPIs must count distinct `Order Id`.",
            "2. Replay must separate order-time fields from shipping-outcome fields.",
            "3. Access logs cover a shorter window and incomplete product overlap.",
            "4. Keep names, street, geo, and IPs out of shareable artifacts.",
            "",
        ]
    )
    return "\n".join(lines)


def render_html_section(profile: dict[str, Any]) -> str:
    txn = profile["files"]["transactions"]
    logs = profile["files"]["access_logs"]
    dictionary = profile["files"]["dictionary"]
    extras = profile["transaction_extras"]
    grain = extras["order_grain"]
    align = extras["dictionary_alignment"]
    overlap = extras["product_overlap_with_logs"]

    def rows_html(headers: list[str], body_rows: list[list[str]]) -> str:
        head = "".join(f"<th scope=\"col\">{escape(h)}</th>" for h in headers)
        body = []
        for row in body_rows:
            cells = "".join(f"<td>{cell}</td>" for cell in row)
            body.append(f"<tr>{cells}</tr>")
        return (
            "<div class=\"table-wrap\" tabindex=\"0\" role=\"region\">"
            "<table>"
            f"<thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody>"
            "</table></div>"
        )

    file_rows = [
        [
            f"<code>{escape(txn['file'])}</code>",
            escape(txn["size_label"]),
            escape(format_int(txn["row_count"])),
            str(txn["column_count"]),
            "Order-item transactions + shipping outcomes",
        ],
        [
            f"<code>{escape(logs['file'])}</code>",
            escape(logs["size_label"]),
            escape(format_int(logs["row_count"])),
            str(logs["column_count"]),
            "Website browsing / demand signal",
        ],
        [
            f"<code>{escape(dictionary['file'])}</code>",
            escape(dictionary["size_label"]),
            escape(format_int(dictionary["row_count"])),
            str(dictionary["column_count"]),
            "Data dictionary",
        ],
    ]

    date_rows = []
    for source_name, dates in (("Transactions", txn["dates"]), ("Access logs", logs["dates"])):
        for date in dates:
            if not date.get("present"):
                continue
            date_rows.append(
                [
                    escape(source_name),
                    f"<code>{escape(date['column'])}</code>",
                    escape(format_int(date["parsed"])),
                    escape(date["min"] or "—"),
                    escape(date["max"] or "—"),
                ]
            )

    key_rows = []
    for key in txn["keys"]:
        if not key.get("present"):
            continue
        note = "Unique PK" if key.get("unique") else "Dimension / foreign key"
        if key["column"] == "Order Id":
            note = "Order grain for distinct-order KPIs"
        key_rows.append(
            [
                f"<code>{escape(key['column'])}</code>",
                escape(format_int(key["distinct"])),
                f"{key['distinct_pct']:.2f}%",
                escape(note),
            ]
        )

    pii_rows = []
    for item in txn["pii"]:
        if not item.get("present"):
            continue
        if item["fully_masked"]:
            status = "Fully masked in source"
        elif item["column"] in {"Latitude", "Longitude"}:
            status = "Location PII — aggregate or drop for demos"
        elif item["column"] in {
            "Customer Fname",
            "Customer Lname",
            "Customer Street",
            "Customer Zipcode",
            "Customer City",
            "Customer State",
        }:
            status = "PII — exclude from shareable fixtures"
        else:
            status = "Present"
        pii_rows.append([f"<code>{escape(item['column'])}</code>", escape(status)])

    for item in logs["pii"]:
        if item.get("present"):
            pii_rows.append(
                [
                    f"<code>{escape(item['column'])}</code> (access logs)",
                    "Network identifier — anonymize or drop for demos",
                ]
            )

    blank_bits = ", ".join(
        f"<code>{escape(b['column'])}</code> {escape(format_int(b['blank_count']))} "
        f"({b['blank_pct']:.2f}%)"
        for b in txn["blank_columns"][:4]
    )
    dist_bits = []
    for col, values in txn["distributions"].items():
        pretty = "; ".join(f"{escape(v['value'])} {escape(format_int(v['count']))}" for v in values[:4])
        dist_bits.append(f"<li><strong>{escape(col)}:</strong> {pretty}</li>")

    return "\n".join(
        [
            PROFILE_START,
            '<section id="profile">',
            "  <h2>Source profile (Day 1)</h2>",
            f"  <p>Generated at <code>{escape(profile['generated_at'])}</code> by "
            "<code>pipelines/profiling/profile_sources.py</code>. "
            "Source CSVs under <code>data/original/</code> were not modified.</p>",
            '  <div class="table-wrap" tabindex="0" role="region" aria-label="File inventory">',
            "    <table>",
            "      <caption>Verified file inventory</caption>",
            "      <thead><tr><th scope=\"col\">File</th><th scope=\"col\">Size</th>"
            "<th scope=\"col\">Rows</th><th scope=\"col\">Columns</th>"
            "<th scope=\"col\">Role</th></tr></thead>",
            "      <tbody>",
            *[
                "        <tr>"
                f"<th scope=\"row\">{r[0]}</th><td>{r[1]}</td><td>{r[2]}</td>"
                f"<td>{r[3]}</td><td>{r[4]}</td></tr>"
                for r in file_rows
            ],
            "      </tbody>",
            "    </table>",
            "  </div>",
            "  <h3>Counts and grain</h3>",
            "  <ul>",
            f"    <li>Transaction grain is order item: "
            f"<strong>{escape(format_int(txn['row_count']))}</strong> rows, "
            f"<strong>{escape(format_int(grain['distinct_orders']))}</strong> distinct "
            f"<code>Order Id</code>, "
            f"<strong>{escape(format_int(grain['orders_with_multiple_items']))}</strong> "
            "multi-item orders.</li>",
            f"    <li>Blank notables: {blank_bits}.</li>",
            f"    <li>Dictionary has {align['dictionary_fields']} field rows vs "
            f"{txn['column_count']} transaction columns. "
            f"Txn-only: {', '.join(f'<code>{escape(c)}</code>' for c in align['in_txn_not_dict']) or 'none'}. "
            f"Dict-only: {', '.join(f'<code>{escape(c)}</code>' for c in align['in_dict_not_txn']) or 'none'}.</li>",
            f"    <li>Access-log product overlap with transactions: "
            f"<strong>{overlap['overlap_count']}</strong> of "
            f"{overlap['log_product_count']} log products "
            f"(txn catalog {overlap['txn_product_count']}).</li>",
            "  </ul>",
            "  <h3>Dates</h3>",
            rows_html(["Source", "Column", "Parsed", "Min", "Max"], date_rows),
            "  <h3>Keys</h3>",
            rows_html(["Field", "Distinct", "% of rows", "Notes"], key_rows),
            "  <h3>Selected distributions</h3>",
            "  <ul>",
            *dist_bits,
            "  </ul>",
            "  <h3>PII notes</h3>",
            rows_html(["Column", "Handling"], pii_rows),
            "  <p>Keep private source data out of commits and demo artifacts. "
            "Use synthetic fixtures for anything shareable.</p>",
            "</section>",
            PROFILE_END,
        ]
    )


def update_html_report(report_path: Path, section_html: str) -> None:
    text = report_path.read_text(encoding="utf-8")
    block = section_html.strip() + "\n"

    if PROFILE_START in text and PROFILE_END in text:
        pattern = re.compile(
            re.escape(PROFILE_START) + r".*?" + re.escape(PROFILE_END),
            re.DOTALL,
        )
        text = pattern.sub(block.rstrip(), text)
    else:
        # Insert nav link and section before interpretation / references.
        if 'href="#profile"' not in text:
            text = text.replace(
                '<li><a href="#interpretation">How to interpret the data</a></li>',
                '<li><a href="#profile">Source profile</a></li>\n'
                '      <li><a href="#interpretation">How to interpret the data</a></li>',
            )
        anchor = '  <section id="interpretation">'
        if anchor not in text:
            raise SystemExit(f"Could not find insertion point in {report_path}")
        text = text.replace(anchor, block + "\n\n" + anchor)

    # Keep the summary table in #source aligned with verified counts.
    report_path.write_text(text, encoding="utf-8")


def sync_source_summary(report_path: Path, profile: dict[str, Any]) -> None:
    """Refresh the short inventory table in the Data source section."""
    txn = profile["files"]["transactions"]
    logs = profile["files"]["access_logs"]
    dictionary = profile["files"]["dictionary"]
    grain = profile["transaction_extras"]["order_grain"]

    order_min = next(d["min"] for d in txn["dates"] if d["column"].startswith("order date"))
    order_max = next(d["max"] for d in txn["dates"] if d["column"].startswith("order date"))
    log_min = next(d["min"] for d in logs["dates"] if d["column"] == "Date")
    log_max = next(d["max"] for d in logs["dates"] if d["column"] == "Date")

    def pretty_day(iso: str | None) -> str:
        if not iso:
            return "—"
        dt = datetime.fromisoformat(iso)
        # Drop leading zero on day without relying on platform %-d.
        return f"{dt.day} {dt.strftime('%b %Y')}"

    summary = f"""    <div class="table-wrap" tabindex="0" role="region" aria-label="Local source files">
      <table>
        <caption>Profile of the files in <code>data/original/</code></caption>
        <thead><tr><th scope="col">File</th><th scope="col">Verified contents</th><th scope="col">Project use</th></tr></thead>
        <tbody>
          <tr><th scope="row"><code>{escape(txn['file'])}</code></th><td>{escape(format_int(txn['row_count']))} order items across {escape(format_int(grain['distinct_orders']))} distinct orders, with {txn['column_count']} columns. Orders were placed from {escape(pretty_day(order_min))} through {escape(pretty_day(order_max))}.</td><td>Primary source for order volume, product demand, sales, and shipping performance.</td></tr>
          <tr><th scope="row"><code>{escape(dictionary['file'])}</code></th><td>{escape(format_int(dictionary['row_count']))} dictionary entries in two columns, <code>FIELDS</code> and <code>DESCRIPTION</code>.</td><td>Starting point for field mappings and metric definitions. Confirm how quantities and financial fields behave before aggregation.</td></tr>
          <tr><th scope="row"><code>{escape(logs['file'])}</code></th><td>{escape(format_int(logs['row_count']))} access-log records with {logs['column_count']} columns. Recorded activity spans {escape(pretty_day(log_min))} through {escape(pretty_day(log_max))}.</td><td>Optional signal of product interest. Assess whether traffic improves demand forecasts over a sales-only baseline.</td></tr>
        </tbody>
      </table>
    </div>"""

    text = report_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r'<div class="table-wrap" tabindex="0" role="region" aria-label="Local source files">.*?</div>',
        re.DOTALL,
    )
    if not pattern.search(text):
        return
    report_path.write_text(pattern.sub(summary.strip(), text), encoding="utf-8")


def json_safe(profile: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(profile, default=str))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Directory with source CSVs (default: <repo>/data/original)",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="JSON output path (default: <repo>/reports/source_profile.json)",
    )
    parser.add_argument(
        "--md-out",
        type=Path,
        default=None,
        help="Markdown output path (default: <repo>/docs/Day1_Source_Profile.md)",
    )
    parser.add_argument(
        "--html-report",
        type=Path,
        default=None,
        help="HTML report to update (default: <repo>/reports/01-project-introduction-and-data-source.html)",
    )
    parser.add_argument("--skip-html", action="store_true", help="Do not update the HTML report")
    args = parser.parse_args()

    root = repo_root()
    data_dir = args.data_dir or (root / "data" / "original")
    json_out = args.json_out or (root / "reports" / "source_profile.json")
    md_out = args.md_out or (root / "docs" / "Day1_Source_Profile.md")
    html_report = args.html_report or (root / "reports" / "01-project-introduction-and-data-source.html")

    for required in (
        data_dir / "DataCoSupplyChainDataset.csv",
        data_dir / "DescriptionDataCoSupplyChain.csv",
        data_dir / "tokenized_access_logs.csv",
    ):
        if not required.exists():
            raise SystemExit(f"Missing source file: {required}")

    profile = build_profile(data_dir)
    safe = json_safe(profile)

    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(safe, indent=2) + "\n", encoding="utf-8")

    md_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.write_text(render_markdown(safe), encoding="utf-8")

    if not args.skip_html:
        update_html_report(html_report, render_html_section(safe))
        sync_source_summary(html_report, safe)

    print(f"Wrote {json_out.relative_to(root)}")
    print(f"Wrote {md_out.relative_to(root)}")
    if not args.skip_html:
        print(f"Updated {html_report.relative_to(root)}")
    txn = safe["files"]["transactions"]
    logs = safe["files"]["access_logs"]
    print(
        f"Profiled transactions={txn['row_count']:,} "
        f"orders={safe['transaction_extras']['order_grain']['distinct_orders']:,} "
        f"access_logs={logs['row_count']:,}"
    )


if __name__ == "__main__":
    main()
