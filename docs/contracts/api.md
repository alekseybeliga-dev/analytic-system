# API Contract (frozen for Wave 1)

Base path: `/api/v1`. JSON, `snake_case`. Dates: `YYYY-MM-DD`. Timestamps: ISO-8601 UTC.

All monetary amounts in API responses are **integer minor units (kopecks)** with suffix `_minor`.
Currency is RUB. Percent values are numbers in `0..100`, rounded to 2 decimals.

## 1. Marketplace sync (owner: ingestion-mocks)

### `POST /api/v1/integrations/sync`

Request body (all fields optional):

```json
{
  "marketplace": "ozon",
  "as_of": "2026-12-22"
}
```

- `marketplace`: `"ozon" | "wb" | null` (null = all active accounts).
- `as_of`: date used as the anchor for deterministic mock data generation
  (default: current date in `Europe/Moscow`).
- If the mock dataset / catalog / default organization and accounts do not exist yet, the endpoint bootstraps them.
- Sync is idempotent: repeating the same request does not create duplicate domain rows.

Response `200`:

```json
{
  "status": "completed",
  "as_of": "2026-12-22",
  "runs": [
    {
      "sync_run_id": "uuid",
      "account_id": "uuid",
      "marketplace": "ozon",
      "status": "completed",
      "stats": {
        "raw_events": 120,
        "products": 12,
        "listings": 16,
        "orders": 45,
        "order_items": 70,
        "returns": 5,
        "finance_operations": 80,
        "purchase_receipts": 3,
        "purchase_receipt_lines": 12,
        "stock_snapshots": 100
      }
    }
  ]
}
```

On failure of one account's run: HTTP `200` if at least one account processed, with run
`status: "failed"` and `error_text`; otherwise HTTP `500` with `{"detail": "..."}`.

### `GET /api/v1/sync-runs?limit=20&offset=0`

```json
{
  "items": [
    {
      "id": "uuid",
      "account_id": "uuid",
      "account_name": "Ozon Demo",
      "marketplace": "ozon",
      "status": "completed",
      "started_at": "2026-12-22T10:00:00Z",
      "finished_at": "2026-12-22T10:00:01Z",
      "error_text": null,
      "stats": {}
    }
  ],
  "total": 1
}
```

Ordered by `started_at DESC`. `limit` default 20, max 100.

## 2. Catalog (owner: ingestion-mocks)

### `GET /api/v1/products?limit=100&offset=0`

```json
{
  "items": [
    {
      "id": "uuid",
      "internal_sku": "SKU-001",
      "name": "Термокружка 500 мл",
      "brand": "EXPIM Home",
      "category": "Посуда",
      "status": "active",
      "listings": [
        {
          "id": "uuid",
          "account_id": "uuid",
          "marketplace": "ozon",
          "external_sku": "OZ-1001",
          "status": "active"
        }
      ]
    }
  ],
  "total": 12
}
```

`limit` default 100, max 500.

## 3. Analytics (owner: analytics-api)

### Metric definitions

All amounts below are in minor units (kopecks).

- `gross_revenue_minor` = sum of `sales_order_items.gross_amount_minor`
  for orders with `status != 'cancelled'` and `sales_orders.business_date` in `[date_from, date_to]`.
- `returns_minor` = sum of `sales_returns.amount_minor`
  for returns with `business_date` in `[date_from, date_to]`.
- `net_revenue_minor` = `gross_revenue_minor - returns_minor`.
- `units_sold_gross` = sum of item quantity for non-cancelled orders in period.
- `units_returned` = sum of return quantity in period.
- `units_sold_net` = `units_sold_gross - units_returned`.
- `return_rate_pct` = `units_returned / units_sold_gross * 100` (0 if no sales).
- `cogs_minor` = `units_sold_net * weighted_avg_unit_cost_minor`, where average cost per
  product is computed over all `purchase_receipt_lines` whose receipt `received_at <= end of date_to`
  (in Europe/Moscow): `sum(amount_base_minor) / sum(quantity)`. Use `Decimal` and round to integer.
  If there are no receipt lines, cost is 0. `cogs_minor` may be negative if `units_sold_net < 0`.
- `marketplace_fees_minor` = `-sum(finance_operations.amount_minor)` for operations with
  `affects_pnl = true`, `business_date` in period, **excluding** category `payout`
  (payout operations must also have `affects_pnl = false`). Includes only operations with
  a non-null `listing_id` (prototype attribution is per listing).
  Positive value = net costs; compensation reduces it.
- `contribution_profit_minor` = `net_revenue_minor - cogs_minor - marketplace_fees_minor`.
- `margin_pct` = `contribution_profit_minor / net_revenue_minor * 100`, rounded 2 decimals;
  `0.0` if `net_revenue_minor == 0`.
- `stock_qty` = sum of `stock_snapshots.quantity` for the latest snapshot per
  `(warehouse_id, listing_id)` with `snapshot_date <= date_to` (restricted to selected accounts/marketplaces).
- `turnover_days` = `stock_qty / (units_sold_net / period_days)` where
  `period_days = (date_to - date_from).days + 1`; `null` if `units_sold_net <= 0`.
  Return a number rounded to 1 decimal.

A product is returned in the list only if it has at least one non-cancelled order item or a return
or a stock snapshot attributable to the selected scope/period. Products are aggregated across
accounts/marketplaces unless `account_id`/`marketplace` filter is provided.

### `GET /api/v1/analytics/products`

Query params (all optional):
- `date_from` (date, default = today - 29 days, Europe/Moscow)
- `date_to` (date, default = today, Europe/Moscow)
- `account_id` (UUID)
- `marketplace` (`ozon` | `wb`)
- `sort` (one of `contribution_profit_minor`, `net_revenue_minor`, `margin_pct`,
  `return_rate_pct`, `units_sold_net`, `turnover_days`, `internal_sku`; default `contribution_profit_minor`)
- `order` (`asc` | `desc`; default `desc`)
- `limit` (default 100, min 1, max 500)
- `offset` (default 0, min 0)

Response `200`:

```json
{
  "period": {"date_from": "2026-11-23", "date_to": "2026-12-22"},
  "currency": "RUB",
  "items": [
    {
      "product_id": "uuid",
      "internal_sku": "SKU-001",
      "product_name": "Термокружка 500 мл",
      "brand": "EXPIM Home",
      "category": "Посуда",
      "marketplaces": ["ozon", "wb"],
      "gross_revenue_minor": 100000,
      "returns_minor": 5000,
      "net_revenue_minor": 95000,
      "cogs_minor": 40000,
      "marketplace_fees_minor": 15000,
      "contribution_profit_minor": 40000,
      "margin_pct": 42.11,
      "units_sold_gross": 10,
      "units_returned": 1,
      "units_sold_net": 9,
      "return_rate_pct": 10.0,
      "stock_qty": 20,
      "turnover_days": 66.7
    }
  ],
  "total": 12
}
```

Sorting: `null` values (e.g. `turnover_days`) always last. `limit`/`offset` apply after sorting;
`total` is the total number of rows before pagination.

Error `400` if `date_from > date_to`: `{"detail": "date_from must be <= date_to"}`.

### `GET /api/v1/analytics/products/{product_id}`

Query params: `date_from`, `date_to` (same defaults as list; no account/marketplace filter, or
optional `account_id`/`marketplace` — implement optional filters consistently if easy, but the
frontend will call without them).

Response `200`:

```json
{
  "product": {
    "id": "uuid",
    "internal_sku": "SKU-001",
    "name": "Термокружка 500 мл",
    "brand": "EXPIM Home",
    "category": "Посуда"
  },
  "period": {"date_from": "2026-11-23", "date_to": "2026-12-22"},
  "currency": "RUB",
  "summary": {
    "gross_revenue_minor": 100000,
    "returns_minor": 5000,
    "net_revenue_minor": 95000,
    "cogs_minor": 40000,
    "marketplace_fees_minor": 15000,
    "contribution_profit_minor": 40000,
    "margin_pct": 42.11,
    "units_sold_gross": 10,
    "units_returned": 1,
    "units_sold_net": 9,
    "return_rate_pct": 10.0,
    "stock_qty": 20,
    "turnover_days": 66.7
  },
  "by_marketplace": [
    {
      "marketplace": "ozon",
      "account_id": "uuid",
      "account_name": "Ozon Demo",
      "gross_revenue_minor": 60000,
      "returns_minor": 3000,
      "net_revenue_minor": 57000,
      "cogs_minor": 24000,
      "marketplace_fees_minor": 9000,
      "contribution_profit_minor": 24000,
      "margin_pct": 42.11,
      "units_sold_gross": 6,
      "units_returned": 1,
      "units_sold_net": 5,
      "return_rate_pct": 16.67
    }
  ],
  "daily": [
    {
      "date": "2026-12-01",
      "gross_revenue_minor": 10000,
      "returns_minor": 0,
      "net_revenue_minor": 10000,
      "cogs_minor": 4000,
      "marketplace_fees_minor": 1500,
      "contribution_profit_minor": 4500,
      "units_sold_net": 1
    }
  ],
  "fee_breakdown": [
    {"category": "commission", "amount_minor": 8000},
    {"category": "logistics", "amount_minor": 5000},
    {"category": "advertising", "amount_minor": 2000}
  ]
}
```

- `fee_breakdown`: only `affects_pnl = true` operations with non-null `listing_id` for this product;
  `amount_minor` = `-sum(amount_minor)` per category (positive expense, negative compensation);
  sum of all `amount_minor` equals `summary.marketplace_fees_minor`. Zero categories may be omitted.
- `daily`: days with activity only, sorted ascending. `units_sold_net` is daily gross units minus daily
  returned units; COGS daily is computed on daily net units using the same average cost.
- `by_marketplace`: one row per (marketplace, account) with activity; metrics as above.
- Product with no sales in period: `summary` with zeros (turnover_days null) and empty arrays.
- Unknown product id: `404` `{"detail": "Product not found"}`.
- `400` if `date_from > date_to`.

Error format: `{"detail": "..."}` for 4xx/5xx; FastAPI validation errors remain default 422.
