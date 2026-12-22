"""End-to-end acceptance checks for the EXPIM prototype.

These tests run against the real FastAPI app and the PostgreSQL test database
(via the shared ``api_client`` / ``db_session`` fixtures). They complement
``tests/integration/test_flow.py`` by checking the frozen API contract field
by field, validating business invariants on synced data, proving that payouts
are excluded from P&L fees, and asserting the dataset contains a loss-making
product and a high-return product.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select

from app.models.entities import FinanceOperation, Product

AS_OF = "2026-12-22"
DATE_FROM = "2026-11-23"
DATE_TO = "2026-12-22"

LIST_URL = "/api/v1/analytics/products"
DETAIL_URL = "/api/v1/analytics/products/{product_id}"

STAT_KEYS = {
    "raw_events",
    "products",
    "listings",
    "orders",
    "order_items",
    "returns",
    "finance_operations",
    "purchase_receipts",
    "purchase_receipt_lines",
    "stock_snapshots",
}

METRIC_KEYS = {
    "gross_revenue_minor",
    "returns_minor",
    "net_revenue_minor",
    "cogs_minor",
    "marketplace_fees_minor",
    "contribution_profit_minor",
    "margin_pct",
    "units_sold_gross",
    "units_returned",
    "units_sold_net",
    "return_rate_pct",
    "stock_qty",
    "turnover_days",
}

LIST_ITEM_KEYS = METRIC_KEYS | {
    "product_id",
    "internal_sku",
    "product_name",
    "brand",
    "category",
    "marketplaces",
}

DETAIL_ITEM_KEYS = {
    "product",
    "period",
    "currency",
    "summary",
    "by_marketplace",
    "daily",
    "fee_breakdown",
}

MARKETPLACE_BREAKDOWN_KEYS = {
    "marketplace",
    "account_id",
    "account_name",
    "gross_revenue_minor",
    "returns_minor",
    "net_revenue_minor",
    "cogs_minor",
    "marketplace_fees_minor",
    "contribution_profit_minor",
    "margin_pct",
    "units_sold_gross",
    "units_returned",
    "units_sold_net",
    "return_rate_pct",
}

DAILY_KEYS = {
    "date",
    "gross_revenue_minor",
    "returns_minor",
    "net_revenue_minor",
    "cogs_minor",
    "marketplace_fees_minor",
    "contribution_profit_minor",
    "units_sold_net",
}


def _round_pct(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    value = (Decimal(numerator) / Decimal(denominator) * Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(value)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _assert_metric_types(metrics: dict) -> None:
    for key in METRIC_KEYS:
        assert key in metrics, f"missing metric key {key}"
    for key in (
        "gross_revenue_minor",
        "returns_minor",
        "net_revenue_minor",
        "cogs_minor",
        "marketplace_fees_minor",
        "contribution_profit_minor",
        "units_sold_gross",
        "units_returned",
        "units_sold_net",
        "stock_qty",
    ):
        assert _is_int(metrics[key]), f"{key} must be integer minor units / units"
    assert isinstance(metrics["margin_pct"], (int, float))
    assert isinstance(metrics["return_rate_pct"], (int, float))
    assert metrics["turnover_days"] is None or isinstance(metrics["turnover_days"], (int, float))
    assert metrics["stock_qty"] >= 0


def _assert_metric_formulas(
    metrics: dict,
    *,
    period_days: int,
    include_turnover: bool = True,
) -> None:
    assert metrics["net_revenue_minor"] == (
        metrics["gross_revenue_minor"] - metrics["returns_minor"]
    )
    assert metrics["contribution_profit_minor"] == (
        metrics["net_revenue_minor"]
        - metrics["cogs_minor"]
        - metrics["marketplace_fees_minor"]
    )
    assert metrics["units_sold_net"] == (
        metrics["units_sold_gross"] - metrics["units_returned"]
    )
    assert metrics["margin_pct"] == _round_pct(
        metrics["contribution_profit_minor"], metrics["net_revenue_minor"]
    )
    assert metrics["return_rate_pct"] == _round_pct(
        metrics["units_returned"], metrics["units_sold_gross"]
    )
    if include_turnover:
        if metrics["units_sold_net"] <= 0:
            assert metrics["turnover_days"] is None
        else:
            expected = (
                Decimal(metrics["stock_qty"])
                * Decimal(period_days)
                / Decimal(metrics["units_sold_net"])
            ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            assert metrics["turnover_days"] == float(expected)


async def _sync(api_client) -> dict:
    response = await api_client.post(
        "/api/v1/integrations/sync", json={"as_of": AS_OF}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_acceptance_sync_and_catalog_contract(api_client, db_session):
    """Sync and catalog endpoints match the frozen contract; repeat sync is idempotent."""
    sync_body = await _sync(api_client)
    assert set(sync_body) == {"status", "as_of", "runs"}
    assert sync_body["status"] == "completed"
    assert sync_body["as_of"] == AS_OF
    assert len(sync_body["runs"]) == 2
    assert {run["marketplace"] for run in sync_body["runs"]} == {"ozon", "wb"}
    for run in sync_body["runs"]:
        assert {"sync_run_id", "account_id", "marketplace", "status", "stats"} <= set(run)
        UUID(run["sync_run_id"])
        UUID(run["account_id"])
        assert run["status"] == "completed"
        assert run["error_text"] is None
        assert set(run["stats"]) == STAT_KEYS
        assert all(_is_int(value) and value > 0 for value in run["stats"].values())

    # sync-runs contract.
    runs_response = await api_client.get("/api/v1/sync-runs?limit=2&offset=0")
    assert runs_response.status_code == 200
    runs_body = runs_response.json()
    assert set(runs_body) == {"items", "total"}
    assert runs_body["total"] == 2
    assert len(runs_body["items"]) == 2
    for item in runs_body["items"]:
        assert set(item) == {
            "id",
            "account_id",
            "account_name",
            "marketplace",
            "status",
            "started_at",
            "finished_at",
            "error_text",
            "stats",
        }
        assert item["account_name"] in {"Ozon Demo", "Wildberries Demo"}
        assert item["marketplace"] in {"ozon", "wb"}
        assert item["status"] == "completed"
        assert item["error_text"] is None
        assert datetime.fromisoformat(item["started_at"].replace("Z", "+00:00"))
        assert datetime.fromisoformat(item["finished_at"].replace("Z", "+00:00"))
        assert datetime.fromisoformat(item["started_at"].replace("Z", "+00:00")) <= datetime.fromisoformat(
            item["finished_at"].replace("Z", "+00:00")
        )
        assert set(item["stats"]) == STAT_KEYS
    started = [item["started_at"] for item in runs_body["items"]]
    assert started == sorted(started, reverse=True)

    # Catalog contract and pagination.
    products_response = await api_client.get("/api/v1/products?limit=5&offset=0")
    assert products_response.status_code == 200
    products_body = products_response.json()
    assert set(products_body) == {"items", "total"}
    assert products_body["total"] == 12
    assert len(products_body["items"]) == 5
    for product in products_body["items"]:
        assert set(product) == {
            "id",
            "internal_sku",
            "name",
            "brand",
            "category",
            "status",
            "listings",
        }
        UUID(product["id"])
        for listing in product["listings"]:
            assert set(listing) == {
                "id",
                "account_id",
                "marketplace",
                "external_sku",
                "status",
            }
            UUID(listing["id"])
            UUID(listing["account_id"])
            assert listing["marketplace"] in {"ozon", "wb"}
    second_page = (
        await api_client.get("/api/v1/products?limit=5&offset=5")
    ).json()
    assert second_page["total"] == 12
    assert len(second_page["items"]) == 5
    assert {p["id"] for p in products_body["items"]}.isdisjoint(
        {p["id"] for p in second_page["items"]}
    )

    analytics_response = await api_client.get(
        LIST_URL, params={"date_from": DATE_FROM, "date_to": DATE_TO, "limit": 500}
    )
    assert analytics_response.status_code == 200
    analytics_before = analytics_response.json()
    assert analytics_before["total"] == 12

    # Repeating the same sync must not create duplicate domain rows or analytics rows.
    await _sync(api_client)
    analytics_after = (
        await api_client.get(
            LIST_URL, params={"date_from": DATE_FROM, "date_to": DATE_TO, "limit": 500}
        )
    ).json()
    assert analytics_after["total"] == analytics_before["total"] == 12
    assert analytics_after["items"] == analytics_before["items"]
    assert (
        await db_session.execute(select(func.count()).select_from(Product))
    ).scalar_one() == 12
    await db_session.close()


async def test_acceptance_analytics_invariants_and_payout_exclusion(api_client, db_session):
    """Synced analytics satisfy contract fields, formulas, and mock-data acceptance criteria."""
    await _sync(api_client)

    response = await api_client.get(
        LIST_URL, params={"date_from": DATE_FROM, "date_to": DATE_TO, "limit": 500}
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"period", "currency", "items", "total"}
    assert body["period"] == {"date_from": DATE_FROM, "date_to": DATE_TO}
    assert body["currency"] == "RUB"
    assert body["total"] == len(body["items"]) == 12

    period_days = (date.fromisoformat(DATE_TO) - date.fromisoformat(DATE_FROM)).days + 1
    for item in body["items"]:
        assert set(item) == LIST_ITEM_KEYS
        UUID(item["product_id"])
        assert isinstance(item["marketplaces"], list)
        assert set(item["marketplaces"]) <= {"ozon", "wb"}
        _assert_metric_types(item)
        _assert_metric_formulas(item, period_days=period_days)

    # Dataset acceptance criteria: at least one loss-making SKU and one high-return SKU.
    loss_making = [item for item in body["items"] if item["contribution_profit_minor"] < 0]
    assert loss_making, "mock dataset must include a loss-making product"
    assert all(item["margin_pct"] < 0 for item in loss_making)
    high_return = [item for item in body["items"] if item["return_rate_pct"] >= 20]
    assert high_return, "mock dataset must include a product with high return rate"
    assert max(item["return_rate_pct"] for item in body["items"]) > 25

    # Default sorting: contribution_profit_minor DESC.
    profits = [item["contribution_profit_minor"] for item in body["items"]]
    assert profits == sorted(profits, reverse=True)

    total_fees_from_api = 0
    detail_fee_sum_total = 0
    all_breakdown_categories: set[str] = set()
    for item in body["items"]:
        detail_response = await api_client.get(
            DETAIL_URL.format(product_id=item["product_id"]),
            params={"date_from": DATE_FROM, "date_to": DATE_TO},
        )
        assert detail_response.status_code == 200, detail_response.text
        detail = detail_response.json()
        assert set(detail) == DETAIL_ITEM_KEYS
        assert set(detail["product"]) == {
            "id",
            "internal_sku",
            "name",
            "brand",
            "category",
        }
        assert detail["product"]["id"] == item["product_id"]
        assert detail["product"]["internal_sku"] == item["internal_sku"]
        assert detail["period"] == body["period"]
        assert detail["currency"] == "RUB"

        summary = detail["summary"]
        assert set(summary) == METRIC_KEYS
        _assert_metric_types(summary)
        _assert_metric_formulas(summary, period_days=period_days)
        assert summary == {key: item[key] for key in METRIC_KEYS}
        assert isinstance(detail["by_marketplace"], list)
        for row in detail["by_marketplace"]:
            assert set(row) == MARKETPLACE_BREAKDOWN_KEYS
            UUID(row["account_id"])
            _assert_metric_formulas(row, period_days=period_days, include_turnover=False)
            assert row["marketplace"] in {"ozon", "wb"}

        # Daily series: ascending dates, formula-consistent rows, no duplicate dates.
        daily = detail["daily"]
        dates = [point["date"] for point in daily]
        assert dates == sorted(dates)
        assert len(dates) == len(set(dates))
        for point in daily:
            assert set(point) == DAILY_KEYS
            for key in (
                "gross_revenue_minor",
                "returns_minor",
                "net_revenue_minor",
                "cogs_minor",
                "marketplace_fees_minor",
                "contribution_profit_minor",
                "units_sold_net",
            ):
                assert _is_int(point[key])
            assert point["net_revenue_minor"] == (
                point["gross_revenue_minor"] - point["returns_minor"]
            )
            assert point["contribution_profit_minor"] == (
                point["net_revenue_minor"]
                - point["cogs_minor"]
                - point["marketplace_fees_minor"]
            )

        # Fee breakdown: signed expense categories sum to summary marketplace fees, no payouts.
        breakdown = detail["fee_breakdown"]
        for row in breakdown:
            assert set(row) == {"category", "amount_minor"}
            assert isinstance(row["category"], str)
            assert _is_int(row["amount_minor"])
            assert row["category"] != "payout"
            all_breakdown_categories.add(row["category"])
        breakdown_sum = sum(row["amount_minor"] for row in breakdown)
        assert breakdown_sum == summary["marketplace_fees_minor"]
        detail_fee_sum_total += breakdown_sum
        total_fees_from_api += summary["marketplace_fees_minor"]

    assert detail_fee_sum_total == total_fees_from_api
    assert "payout" not in all_breakdown_categories

    # Independent DB check: payout operations are non-P&L / unattributed, and API fees
    # equal the sum of only P&L-relevant product-attributed finance operations.
    payout_ops = (
        await db_session.execute(
            select(FinanceOperation).where(FinanceOperation.category == "payout")
        )
    ).scalars().all()
    assert payout_ops, "mock dataset must include payout operations"
    assert all(op.affects_pnl is False for op in payout_ops)
    assert all(op.listing_id is None for op in payout_ops)
    assert sum(-op.amount_minor for op in payout_ops) > 0

    expected_fees = (
        await db_session.execute(
            select(func.coalesce(func.sum(-FinanceOperation.amount_minor), 0)).where(
                FinanceOperation.affects_pnl.is_(True),
                FinanceOperation.category != "payout",
                FinanceOperation.listing_id.is_not(None),
                FinanceOperation.business_date >= date.fromisoformat(DATE_FROM),
                FinanceOperation.business_date <= date.fromisoformat(DATE_TO),
            )
        )
    ).scalar_one()
    assert int(expected_fees) == total_fees_from_api

    # Even if a payout row is attributed to a listing, it must not change product fees.
    from app.models.entities import ProductListing

    target_item = next(
        item for item in body["items"] if item["marketplace_fees_minor"] > 0
    )
    listing = (
        await db_session.execute(
            select(ProductListing).where(
                ProductListing.product_id == UUID(target_item["product_id"])
            )
        )
    ).scalars().first()
    assert listing is not None
    db_session.add(
        FinanceOperation(
            account_id=listing.account_id,
            listing_id=listing.id,
            external_id="QA-PAYOUT-LINKED-TO-LISTING",
            category="payout",
            occurred_at=datetime.fromisoformat(f"{DATE_TO}T12:00:00+00:00"),
            business_date=date.fromisoformat(DATE_TO),
            amount_minor=-9_999_999,
            currency="RUB",
            affects_pnl=False,
        )
    )
    await db_session.flush()
    detail_after_payout = await api_client.get(
        DETAIL_URL.format(product_id=target_item["product_id"]),
        params={"date_from": DATE_FROM, "date_to": DATE_TO},
    )
    assert detail_after_payout.status_code == 200
    assert (
        detail_after_payout.json()["summary"]["marketplace_fees_minor"]
        == target_item["marketplace_fees_minor"]
    )
    assert all(
        row["category"] != "payout"
        for row in detail_after_payout.json()["fee_breakdown"]
    )

    # Error contract: invalid date range (400) and unknown product (404).
    bad_range = await api_client.get(
        LIST_URL, params={"date_from": DATE_TO, "date_to": DATE_FROM}
    )
    assert bad_range.status_code == 400
    assert bad_range.json() == {"detail": "date_from must be <= date_to"}

    bad_detail_range = await api_client.get(
        DETAIL_URL.format(product_id=body["items"][0]["product_id"]),
        params={"date_from": DATE_TO, "date_to": DATE_FROM},
    )
    assert bad_detail_range.status_code == 400
    assert bad_detail_range.json() == {"detail": "date_from must be <= date_to"}

    missing = await api_client.get(
        DETAIL_URL.format(product_id="00000000-0000-0000-0000-000000000000"),
        params={"date_from": DATE_FROM, "date_to": DATE_TO},
    )
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Product not found"}

    await db_session.close()
