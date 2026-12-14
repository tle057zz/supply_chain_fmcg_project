# Day 1 — Batch Contract v0

Version: **v0** · Owner: Data platform  
Purpose: Define how each released source chunk is identified, verified, and timed before Day 2 replay splits history into batches.

Aligns with `SupplyChainIQ_Project_Plan.md` §5.2. This document is the contract only — batch files, watermarks, and idempotent ingest land in Days 2–3.

---

## 1. Scope

| Source | Bronze table | Event clock field(s) |
|---|---|---|
| Transactions (order items + later outcomes) | `bronze.order_items` | Order: `order date (DateOrders)` · Outcome: `shipping date (DateOrders)` / delivery fields |
| Access logs | `bronze.access_logs` | `Date` |
| Data dictionary | `bronze.data_dictionary` | N/A (reference, not replayed as timed batches) |

Full CSV loads used for Day 1 Bronze bootstrap are a **one-shot seed**, not a replay batch. Replay batches must still carry this contract once Day 2 slicing starts.

---

## 2. Required metadata (every batch)

| Field | Type | Description |
|---|---|---|
| `batch_id` | string | Stable unique ID for the released chunk |
| `source_name` | string | `transactions` \| `access_logs` |
| `schema_version` | string | Column contract ID, e.g. `bronze_order_items_v1` |
| `checksum` | string | `sha256:` + hex digest of exact batch payload bytes |
| `row_count` | int | Rows in the payload (excludes header) |
| `event_time_start` | timestamptz / ISO-8601 | Min business event time in the batch |
| `event_time_end` | timestamptz / ISO-8601 | Max business event time in the batch |
| `ingestion_time` | timestamptz / ISO-8601 | UTC wall clock when Bronze accepted the batch |
| `event_type` | string | `order` \| `shipping_outcome` \| `access_log` (Day 2+) |
| `replay_profile` | string | `clean` \| `anomaly_*` (Day 2+) |

Optional but recommended: `predecessor_batch_id`, `notes`.

---

## 3. Field rules

### `batch_id`

Format:

```text
{source}_{event_type}_{yyyy-mm-dd}_{seq:04d}
```

Examples:

- `transactions_order_2015-01-01_0001`
- `transactions_shipping_outcome_2015-01-03_0001`
- `access_logs_access_log_2017-09-01_0001`

Rules:

- Immutable once published.
- Unique across the environment.
- Re-ingest of the same `batch_id` must not create duplicate Bronze rows (Day 3 idempotency).

### `checksum`

- Algorithm: **SHA-256** over the exact file bytes as released (including header, encoding, line endings).
- Prefix: `sha256:`.
- Verify **before** load. Mismatch → reject batch; do not partially apply.
- Changing anomaly injection or slicing requires a **new** `batch_id` and checksum.

### `event_time_*` vs `ingestion_time`

| Clock | Meaning | Used for |
|---|---|---|
| **Event time** | Dates inside the historical CSV | Ordering replay, KPI “as of” watermark, no future leakage |
| **Ingestion time** | When the platform loaded the batch | Run history, freshness, ops SLAs |

Demo/UI metrics follow the **simulation watermark** (advanced by released `event_time_end`), not wall-clock “today”.

### `schema_version`

| Value | Applies to |
|---|---|
| `bronze_order_items_v1` | 53-column transaction layout in `001_bronze_raw.sql` |
| `bronze_access_logs_v1` | 8-column access-log layout |
| `bronze_data_dictionary_v1` | Dictionary seed (non-batched reference) |

Bump the version when columns or meanings change; do not silently reuse.

---

## 4. Order vs shipping outcome (contract note for Day 2)

Transaction history must be released as **separate event types**:

| `event_type` | Included at release | Must NOT include |
|---|---|---|
| `order` | Identity, product, commercial, schedule/mode known at order time, `order date` | `shipping date`, actual ship days, `Delivery Status`, `Late_delivery_risk` |
| `shipping_outcome` | Same natural keys + outcome fields, `shipping date` | Nothing that invents outcomes before their event time |

Access logs use `event_type = access_log` on their own timeline (overlap with transactions: Sep 2017–Jan 2018 only).

---

## 5. Acceptance checks (ingest gate)

A batch is **accepted** only if all pass:

1. `batch_id` well-formed and not in conflict (or explicit replay/replace).
2. `checksum` matches payload bytes.
3. `row_count` matches parsed rows.
4. `schema_version` is known.
5. `event_time_start` ≤ `event_time_end`.
6. For ordered replay: `event_time_start` ≥ current watermark (no silent backfill without a controlled replay path).
7. Order batches contain no future shipping-outcome fields (Day 2+ validation).

Rejected batches go to quarantine / ops visibility (Day 3); they must not advance the watermark.

---

## 6. Example envelope (illustrative)

```json
{
  "batch_id": "transactions_order_2015-01-01_0001",
  "source_name": "transactions",
  "event_type": "order",
  "schema_version": "bronze_order_items_v1",
  "checksum": "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "row_count": 1000,
  "event_time_start": "2015-01-01T00:00:00",
  "event_time_end": "2015-01-02T18:44:00",
  "ingestion_time": "2026-12-10T05:40:00Z",
  "replay_profile": "clean"
}
```

---

## 7. Day 1 bootstrap vs later replay

| Mode | What we did / will do | Contract |
|---|---|---|
| **Day 1 seed** | Full CSV → Render Bronze via `load_bronze_render.py` | Counts reconciled; treat as pre-watermark load |
| **Day 2+ replay** | ~1k-row chronological batches with order/outcome split | Full metadata above on every release |

Suggested initial watermark after seed: unset / `null` until first replay batch is released, **or** set to max seeded `order_date` only if demo starts mid-history (document the choice in Day 2).

---

## 8. Out of scope for this document

- Generating batch files and checksums (Day 2)
- Checkpoint table / restartable watermark (Day 2)
- Idempotent Bronze write path and quarantine tables (Day 3)
- Anomaly-injected profiles (Day 2)

---

## Done criteria (Day 1 task 4)

- [x] `batch_id`, `checksum`, `event_time`, `ingestion_time` defined
- [x] Two-clock rule and order/outcome separation called out
- [x] Accept/reject gate listed for ingest
