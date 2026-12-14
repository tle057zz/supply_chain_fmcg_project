# Day 1 — Source CSV Profile

Generated at `2026-12-10T01:21:40Z` by `pipelines/profiling/profile_sources.py`.
Verified against files in `data/original/` (encoding: Latin-1). Do not modify those files.

| File | Size | Rows | Columns | Role |
|---|---|---|---|---|
| `DataCoSupplyChainDataset.csv` | 91.47 MB | 180,519 | 53 | Order-item transactions + shipping outcomes |
| `tokenized_access_logs.csv` | 91.02 MB | 469,977 | 8 | Website browsing / demand signal |
| `DescriptionDataCoSupplyChain.csv` | 3.4 KB | 52 | 2 | Data dictionary |

---

## 1. Transactions

### Counts

- **180,519** item-level rows; **53** columns.
- Grain is **order item**, not order: **65,752** distinct `Order Id`.
- **45,902** orders have more than one item.
- Blank/null notables:
  - `Product Description`: 180,519 (100.00%)
  - `Order Zipcode`: 155,679 (86.24%)
  - `Customer Lname`: 8 (0.00%)
  - `Customer Zipcode`: 3 (0.00%)

### Dates

| Column | Parsed | Fail | Min | Max |
|---|---|---|---|---|
| `order date (DateOrders)` | 180,519 | 0 | 2015-01-01 00:00:00 | 2018-01-31 23:38:00 |
| `shipping date (DateOrders)` | 180,519 | 0 | 2015-01-03 00:00:00 | 2018-02-06 22:14:00 |

### Keys

| Field | Distinct | Notes |
|---|---|---|
| `Order Id` | 65,752 (36.42%) | Order grain; use for distinct-order KPIs |
| `Order Item Id` | 180,519 (100.00%) | Natural primary key for source rows |
| `Customer Id` | 20,652 (11.44%) | Customer dimension |
| `Order Customer Id` | 20,652 (11.44%) | Matches Customer Id |
| `Product Card Id` | 118 (0.07%) | Product dimension |
| `Order Item Cardprod Id` | 118 (0.07%) | Matches Product Card Id |
| `Category Id` | 51 (0.03%) | Category dimension |
| `Department Id` | 11 (0.01%) | Department dimension |
| `Product Category Id` | 51 (0.03%) | Matches Category Id |

### Distributions

- **Delivery Status:** Late delivery 98,977 · Advance shipping 41,592 · Shipping on time 32,196 · Shipping canceled 7,754
- **Late_delivery_risk:** 1 98,977 · 0 81,542
- **Shipping Mode:** Standard Class 107,752 · Second Class 35,216 · First Class 27,814 · Same Day 9,737
- **Market:** LATAM 51,594 · Europe 50,252 · Pacific Asia 41,260 · USCA 25,799 · Africa 11,614
- **Type:** DEBIT 69,295 · TRANSFER 49,883 · PAYMENT 41,725 · CASH 19,616

### Dictionary alignment

- Dictionary fields: **52**; transaction columns: **53**.
- In txn but not dict: `Order Zipcode`, `shipping date (DateOrders)`.
- In dict but not txn: `Shipping date (DateOrders)`.

### PII notes

| Column | Status |
|---|---|
| `Customer Email` | Fully masked |
| `Customer Fname` | PII present — exclude from shareable fixtures |
| `Customer Lname` | PII present — exclude from shareable fixtures |
| `Customer Password` | Fully masked |
| `Customer Street` | PII present — exclude from shareable fixtures |
| `Customer City` | Present |
| `Customer State` | Present |
| `Customer Zipcode` | PII present — exclude from shareable fixtures |
| `Customer Country` | Present |
| `Latitude` | Precise coordinates (location PII) |
| `Longitude` | Precise coordinates (location PII) |

---

## 2. Access logs

- **469,977** rows; **8** columns.
- Distinct: 76 `Product` · 33 `Category` · 3,340 `ip` · 152 `url`.

### Dates

| Column | Parsed | Fail | Min | Max |
|---|---|---|---|---|
| `Date` | 469,977 | 0 | 2017-09-01 06:00:00 | 2018-01-31 23:58:00 |

### PII

- `ip`: real IPv4 values — anonymize/hash/drop for public demos.

### Product overlap with transactions

- Txn products: 118 · Log products: 76 · Overlap: **72**.

---

## 3. Data dictionary

- **52** rows · columns `FIELDS`, `DESCRIPTION`.
- `FIELDS` is unique.
- No PII; documentation only.

---

## Implications

1. Bronze grain for transactions = order item (`Order Item Id`); order KPIs must count distinct `Order Id`.
2. Replay must separate order-time fields from shipping-outcome fields.
3. Access logs cover a shorter window and incomplete product overlap.
4. Keep names, street, geo, and IPs out of shareable artifacts.
