# Day 1 — KPI Catalog v0

Version: **v0** · Owner: Analytics / platform · Scope: P1 Gold shipping & commercial KPIs  
Source grain: DataCo transaction rows in `data/original/DataCoSupplyChainDataset.csv` (Bronze `bronze.order_items`)  
Reference totals below are full-history, all rows, unless a filter is stated.

Aligns with `SupplyChainIQ_Project_Plan.md` §5.6. Refine formulas after Silver typing and cancellation policy sign-off.

---

## Catalog summary

| KPI ID | Name | Grain | Primary source fields | Full-history reference |
|---|---|---|---|---|
| `orders` | Distinct orders | Order | `Order Id` | **65,752** |
| `units` | Units ordered | Order item | `Order Item Quantity` | **384,079** |
| `revenue` | Net revenue | Order item | `Order Item Total` | **33,054,402.38** |
| `profit` | Profit | Order item | `Order Profit Per Order` (= `Benefit per order`) | **3,966,902.97** |
| `late_shipping_rate` | Late shipping rate | Order item outcome | `Late_delivery_risk`, `Delivery Status` | **54.83%** (98,977 / 180,519) |

---

## 1. `orders` — Distinct orders

| Attribute | Definition |
|---|---|
| **Business meaning** | Number of unique customer orders in scope |
| **Formula** | `COUNT(DISTINCT order_id)` |
| **Grain** | Order |
| **Source** | `Order Id` → Bronze `order_id` |
| **Filters (v0)** | None by default. Document any status exclusions when added (e.g. `CANCELED`, `SUSPECTED_FRAUD`) |
| **Units** | Count of orders |
| **Denominator** | N/A |
| **Guardrails** | Never use CSV row count as order volume (item grain ≠ order grain) |
| **Reference** | 65,752 distinct orders over 180,519 item rows |

---

## 2. `units` — Units ordered

| Attribute | Definition |
|---|---|
| **Business meaning** | Total product units on order lines |
| **Formula** | `SUM(order_item_quantity)` over validated item rows |
| **Grain** | Order item |
| **Source** | `Order Item Quantity` → Bronze `order_item_quantity` |
| **Filters (v0)** | Include all statuses until cancellation policy is fixed |
| **Units** | Product units |
| **Guardrails** | Cast to numeric in Silver; quarantine non-numeric / negative quantities |
| **Reference** | 384,079 |

---

## 3. `revenue` — Net revenue

| Attribute | Definition |
|---|---|
| **Business meaning** | Net sales after line discount |
| **Formula** | `SUM(order_item_total)` over validated item rows |
| **Grain** | Order item |
| **Source (primary)** | `Order Item Total` → Bronze `order_item_total` |
| **Related (not primary)** | `Sales` = gross line value before netting the same way; full-history `SUM(Sales)` = 36,784,735.01. Do **not** mix `Sales` and `Order Item Total` in one KPI without labeling |
| **Filters (v0)** | Include all rows; exclusion of canceled shipments TBD |
| **Units** | Currency (source has no explicit currency code; treat as source dollars) |
| **Guardrails** | Line-level additive. Reconcile Gold vs Silver/source after each pipeline change |
| **Reference** | 33,054,402.38 |

**Why not `Sales`?** Dictionary labels `Sales` as “Value in sales” and `Order Item Total` as “Total amount per order” (line amount). Empirically `Sales` ≥ `Order Item Total` on most rows; net commercial KPI uses `Order Item Total`.

---

## 4. `profit` — Profit

| Attribute | Definition |
|---|---|
| **Business meaning** | Earnings attributed to order lines |
| **Formula** | `SUM(order_profit_per_order)` over validated item rows |
| **Grain** | Order item (additive) |
| **Source** | `Order Profit Per Order` → Bronze `order_profit_per_order` |
| **Equivalent field** | `Benefit per order` is identical on all 180,519 rows; pick one canonical column in Silver (`order_profit`) |
| **Filters (v0)** | Include all rows |
| **Units** | Currency (same caveat as revenue) |
| **Guardrails** | Despite the name “Per Order”, values **differ across items on multi-item orders**. Summing once per `Order Id` under-counts. Always sum at item grain |
| **Reference** | 3,966,902.97 |

**Derived (not in Day 1 required set, for later):**
- `profit_margin` = `profit / revenue` (guard zero revenue)
- `aov` = `revenue / orders`

---

## 5. `late_shipping_rate` — Late shipping rate

| Attribute | Definition |
|---|---|
| **Business meaning** | Share of shipped line outcomes that were late |
| **Formula (v0 default)** | `COUNT(*) FILTER (WHERE late_delivery_risk = '1') / COUNT(*)` |
| **Alternate (excl. canceled)** | Late rows / rows where `delivery_status <> 'Shipping canceled'` → 98,977 / 172,765 = **57.29%** |
| **Grain** | Order item outcome (same rate at order grain here: no mixed late/on-time items within an order) |
| **Source** | `Late_delivery_risk` (1/0); agrees 100% with `Delivery Status = 'Late delivery'` |
| **Eligibility** | Outcome metric — **unavailable at order-creation time**. Use only after shipping outcome events exist in replay |
| **Filters** | v0 dashboard default = all rows. Document if product switches to exclude `Shipping canceled` |
| **Units** | Ratio (display as %) |
| **Denominator** | Eligible outcome rows (see filters) |
| **Guardrails** | Not a customer-delivery SLA (dictionary: shipping timestamp is dispatch). Do not use actual days / delivery status as order-time model features |
| **Reference** | 54.83% (98,977 / 180,519) |

**Slice dimensions (P1):** `market`, `shipping_mode`, time from `order_date` / outcome date.

For market × shipping mode, a released outcome uses its own shipping mode and the
order's market when known. If that order is not yet in Gold, count the outcome
under `UNKNOWN` market so the slices still add up to the overall KPI. A later
snapshot attributes it to the order's market once that order is available.

---

## Open decisions (resolve in Silver / Day 4 Gold)

1. Cancelled / fraud orders: include or exclude from `orders`, `revenue`, `profit`, `units`?
2. Confirm currency and rounding (2 dp vs source float).
3. Standardize late-rate denominator: all rows vs exclude `Shipping canceled`.
4. ~~Publish snapshot timestamp with every Gold KPI response for UI freshness.~~ → **Resolved (Day 4.4):** `gold.current_snapshot.snapshot_at`; see `docs/Day4_Snapshot_Contract_v0.md`.

---

## Reconciliation checklist

After Bronze → Silver → Gold changes, re-check:

| KPI | SQL sketch (Bronze text cast) |
|---|---|
| orders | `SELECT COUNT(DISTINCT order_id) FROM bronze.order_items` |
| units | `SELECT SUM(order_item_quantity::numeric) FROM bronze.order_items` |
| revenue | `SELECT SUM(order_item_total::numeric) FROM bronze.order_items` |
| profit | `SELECT SUM(order_profit_per_order::numeric) FROM bronze.order_items` |
| late_shipping_rate | `SELECT AVG((late_delivery_risk = '1')::int) FROM bronze.order_items` |

Expected full-load answers: **65752 / 384079 / 33054402.38 / 3966902.97 / ~0.5483**.
