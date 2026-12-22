from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.integrations.adapters import MockOzonAdapter, MockWbAdapter
from app.models.entities import (
    FinanceOperation,
    MarketplaceAccount,
    Organization,
    Product,
    ProductListing,
    PurchaseReceipt,
    PurchaseReceiptLine,
    RawMarketplaceEvent,
    SalesOrder,
    SalesOrderItem,
    SalesReturn,
    StockSnapshot,
    Supplier,
    SyncRun,
    Warehouse,
)
from app.modules.marketplaces.service import sync_marketplaces

AS_OF = date(2026, 12, 22)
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
DOMAIN_MODELS = [
    Organization,
    MarketplaceAccount,
    Product,
    ProductListing,
    Supplier,
    Warehouse,
    SalesOrder,
    SalesOrderItem,
    SalesReturn,
    FinanceOperation,
    PurchaseReceipt,
    PurchaseReceiptLine,
    StockSnapshot,
]


async def _count(session, model) -> int:
    return (await session.execute(select(func.count()).select_from(model))).scalar_one()


async def _counts(session) -> dict[str, int]:
    result = {}
    for model in DOMAIN_MODELS:
        result[model.__tablename__] = await _count(session, model)
    result["raw_marketplace_events"] = await _count(session, RawMarketplaceEvent)
    return result


async def test_bootstrap_and_sync_fills_tables(db_session):
    results = await sync_marketplaces(db_session, as_of=AS_OF)

    assert len(results) == 2
    assert {r.marketplace for r in results} == {"ozon", "wb"}
    assert all(r.status == "completed" for r in results)
    for result in results:
        assert STAT_KEYS <= set(result.stats)
        assert all(result.stats[key] > 0 for key in STAT_KEYS)
        assert result.error_text is None

    runs = (
        await db_session.execute(select(SyncRun).order_by(SyncRun.started_at))
    ).scalars().all()
    assert len(runs) == 2
    assert all(run.status == "completed" for run in runs)
    assert all(run.stats and STAT_KEYS <= set(run.stats) for run in runs)
    assert all(run.finished_at is not None for run in runs)
    assert all(run.started_at is not None for run in runs)

    org = (await db_session.execute(select(Organization))).scalars().one()
    assert org.name == "EXPIM Демо"
    accounts = (await db_session.execute(select(MarketplaceAccount))).scalars().all()
    assert {(a.marketplace, a.name) for a in accounts} == {
        ("ozon", "Ozon Demo"),
        ("wb", "Wildberries Demo"),
    }

    assert await _count(db_session, Product) == 12
    assert await _count(db_session, ProductListing) == 16
    listings = (await db_session.execute(select(ProductListing))).scalars().all()
    account_map = {a.id: a.marketplace for a in accounts}
    mp_counts: dict[str, int] = {}
    for listing in listings:
        mp = account_map[listing.account_id]
        mp_counts[mp] = mp_counts.get(mp, 0) + 1
    assert mp_counts == {"ozon": 8, "wb": 8}
    external_skus = {listing.external_sku for listing in listings}
    assert len(external_skus) == 16

    orders = (await db_session.execute(select(SalesOrder))).scalars().all()
    assert len(orders) > 40
    assert {o.status for o in orders} <= {"delivered", "cancelled"}
    cancelled = [o for o in orders if o.status == "cancelled"]
    delivered = [o for o in orders if o.status == "delivered"]
    assert len(cancelled) > 0
    assert len(delivered) > len(cancelled) * 3
    order_dates = {o.business_date for o in orders}
    assert min(order_dates) == AS_OF - timedelta(days=44)
    assert max(order_dates) == AS_OF

    # Cancelled orders don't get finance operations or returns.
    cancelled_ids = {o.id for o in cancelled}
    finance = (await db_session.execute(select(FinanceOperation))).scalars().all()
    assert not any(f.related_order_id in cancelled_ids for f in finance)
    returns = (await db_session.execute(select(SalesReturn))).scalars().all()
    assert len(returns) >= 3
    assert returns
    assert not any(r.order_item_id is None for r in returns)

    # Return dates: order business_date + 1..4 days, not after as_of.
    order_by_id = {o.id: o for o in orders}
    items = (await db_session.execute(select(SalesOrderItem))).scalars().all()
    item_by_id = {i.id: i for i in items}
    for ret in returns:
        assert ret.listing_id is not None
        item = item_by_id[ret.order_item_id]
        order = order_by_id[item.order_id]
        delta = (ret.business_date - order.business_date).days
        assert 1 <= delta <= 4
        assert ret.business_date <= AS_OF
        assert ret.amount_minor > 0
        assert ret.quantity > 0

    # Finance assertions required by analytics attribution.
    assert finance
    fee_ops = [f for f in finance if f.affects_pnl]
    payout_ops = [f for f in finance if f.category == "payout"]
    assert payout_ops
    for op in payout_ops:
        assert op.affects_pnl is False
        assert op.listing_id is None
        assert op.related_order_id is None
    for op in fee_ops:
        assert op.category != "payout"
        assert op.listing_id is not None
    categories = {f.category for f in finance}
    assert {"commission", "logistics", "acquiring", "payout"} <= categories
    assert any(f.category == "compensation" and f.amount_minor > 0 for f in finance)
    commission_op = next(f for f in finance if f.category == "commission")
    assert commission_op.amount_minor < 0
    assert commission_op.related_order_id is not None

    # Purchases: 2-3 receipts, all products covered, base amount formula.
    receipts = (await db_session.execute(select(PurchaseReceipt))).scalars().all()
    assert 2 <= len(receipts) <= 3
    assert len({r.document_no for r in receipts}) == len(receipts)
    for receipt in receipts:
        assert receipt.exchange_rate == Decimal("1")
        assert receipt.currency == "RUB"
        lines = (
            await db_session.execute(
                select(PurchaseReceiptLine).where(
                    PurchaseReceiptLine.receipt_id == receipt.id
                )
            )
        ).scalars().all()
        assert len(lines) == 12
        for line in lines:
            assert line.amount_base_minor == line.quantity * line.unit_cost_minor
        assert await _count(db_session, PurchaseReceiptLine) > 0

    # Stock snapshots: daily per listing and warehouse, unique, positive qty.
    snapshots = (await db_session.execute(select(StockSnapshot))).scalars().all()
    assert len(snapshots) == 16 * 45
    assert all(s.quantity > 0 for s in snapshots)
    assert all(s.snapshot_date <= AS_OF for s in snapshots)
    assert max(s.snapshot_date for s in snapshots) == AS_OF
    assert len({(s.warehouse_id, s.listing_id, s.snapshot_date) for s in snapshots}) == len(
        snapshots
    )
    assert await _count(db_session, Warehouse) == 2

    # Raw events stored with checksum and processed_at.
    raw_events = (await db_session.execute(select(RawMarketplaceEvent))).scalars().all()
    assert raw_events
    assert all(len(e.checksum) == 64 for e in raw_events)
    assert all(e.processed_at is not None for e in raw_events)
    assert {e.entity_type for e in raw_events} >= {
        "product",
        "listing",
        "order",
        "order_item",
        "return",
        "finance_operation",
        "stock_snapshot",
        "purchase_receipt",
    }
    assert await _count(db_session, RawMarketplaceEvent) > 0
    await db_session.close()


async def test_repeat_sync_same_as_of_is_idempotent(db_session):
    await sync_marketplaces(db_session, as_of=AS_OF)
    first_counts = await _counts(db_session)
    raw_count = await _count(db_session, RawMarketplaceEvent)

    second_results = await sync_marketplaces(db_session, as_of=AS_OF)
    assert all(r.status == "completed" for r in second_results)
    second_counts = await _counts(db_session)
    assert second_counts == first_counts
    assert await _count(db_session, RawMarketplaceEvent) == raw_count
    assert await _count(db_session, SyncRun) == 4
    await db_session.close()


async def test_daily_data_is_stable_across_as_of(db_session):
    await sync_marketplaces(db_session, as_of=AS_OF)
    stable_day = AS_OF - timedelta(days=10)
    day_orders_before = (
        await db_session.execute(
            select(SalesOrder)
            .where(SalesOrder.business_date == stable_day)
            .order_by(SalesOrder.external_order_id)
        )
    ).scalars().all()
    snapshot_before = [
        (o.external_order_id, o.status, o.total_amount_minor, o.ordered_at)
        for o in day_orders_before
    ]

    await sync_marketplaces(db_session, as_of=AS_OF + timedelta(days=1))
    day_orders_after = (
        await db_session.execute(
            select(SalesOrder)
            .where(SalesOrder.business_date == stable_day)
            .order_by(SalesOrder.external_order_id)
        )
    ).scalars().all()
    snapshot_after = [
        (o.external_order_id, o.status, o.total_amount_minor, o.ordered_at)
        for o in day_orders_after
    ]
    assert snapshot_after == snapshot_before
    # New day was added for both accounts.
    new_day_orders = (
        await db_session.execute(
            select(SalesOrder).where(SalesOrder.business_date == AS_OF + timedelta(days=1))
        )
    ).scalars().all()
    assert new_day_orders
    # No duplicate orders for the same account/external id.
    total_orders = await _count(db_session, SalesOrder)
    keys = (
        await db_session.execute(
            select(SalesOrder.account_id, SalesOrder.external_order_id)
        )
    ).all()
    assert len(set(keys)) == total_orders
    await db_session.close()


async def test_marketplace_filter_syncs_only_selected_account(db_session):
    results = await sync_marketplaces(db_session, marketplace="wb", as_of=AS_OF)
    assert len(results) == 1
    assert results[0].marketplace == "wb"
    assert results[0].status == "completed"

    # Catalog is bootstrapped for both marketplaces, only wb data is synced.
    assert await _count(db_session, Product) == 12
    assert await _count(db_session, ProductListing) == 16
    accounts = (await db_session.execute(select(MarketplaceAccount))).scalars().all()
    wb_account = next(a for a in accounts if a.marketplace == "wb")
    ozon_account = next(a for a in accounts if a.marketplace == "ozon")
    assert await _count(db_session, SalesOrder) > 0
    wb_orders = await _count(
        db_session,
        SalesOrder,
    )
    ozon_orders = (
        await db_session.execute(
            select(func.count()).select_from(SalesOrder).where(SalesOrder.account_id == ozon_account.id)
        )
    ).scalar_one()
    wb_orders_count = (
        await db_session.execute(
            select(func.count()).select_from(SalesOrder).where(SalesOrder.account_id == wb_account.id)
        )
    ).scalar_one()
    assert wb_orders == wb_orders_count
    assert ozon_orders == 0
    raw_accounts = (
        await db_session.execute(select(RawMarketplaceEvent.account_id).distinct())
    ).scalars().all()
    assert raw_accounts == [wb_account.id]
    await db_session.close()


def test_adapters_are_deterministic_and_share_window_data():
    ozon_a = MockOzonAdapter(as_of=AS_OF)
    ozon_b = MockOzonAdapter(as_of=AS_OF)
    wb = MockWbAdapter(as_of=AS_OF)

    assert ozon_a.fetch_orders() == ozon_b.fetch_orders()
    assert len(ozon_a.fetch_products()) == 12
    assert len(ozon_a.fetch_listings()) == 8
    assert {l["external_sku"][:3] for l in ozon_a.fetch_listings()} == {"OZ-"}
    assert {l["external_sku"][:3] for l in wb.fetch_listings()} == {"WB-"}

    # Same calendar day yields identical order data regardless of as_of.
    next_day_ozon = MockOzonAdapter(as_of=AS_OF + timedelta(days=1))
    def day_orders(adapter, day):
        return [o for o in adapter.fetch_orders() if o["business_date"] == day.isoformat()]

    assert day_orders(ozon_a, AS_OF - timedelta(days=5)) == day_orders(
        next_day_ozon, AS_OF - timedelta(days=5)
    )

    # Returns obey date constraints and finance attribution rules.
    returns = ozon_a.fetch_returns()
    assert returns
    orders = {o["external_order_id"]: o for o in ozon_a.fetch_orders()}
    for ret in returns:
        order = orders[ret["order_external_id"]]
        assert order["status"] != "cancelled"
        assert ret["business_date"] <= AS_OF.isoformat()
        assert (
            date.fromisoformat(ret["business_date"])
            - date.fromisoformat(order["business_date"])
        ).days in (1, 2, 3, 4)

    ops = ozon_a.fetch_finance_operations()
    payouts = [o for o in ops if o["category"] == "payout"]
    assert payouts and all(
        o["affects_pnl"] is False and o["listing_external_sku"] is None for o in payouts
    )
    pnl_ops = [o for o in ops if o["affects_pnl"]]
    assert pnl_ops and all(o["listing_external_sku"] is not None for o in pnl_ops)

    receipts = ozon_a.fetch_purchase_receipts()
    assert 2 <= len(receipts) <= 3
    for receipt in receipts:
        assert len(receipt["lines"]) == 12
        for line in receipt["lines"]:
            assert line["amount_base_minor"] == line["quantity"] * line["unit_cost_minor"]


async def test_product_margins_and_return_rates_dataset(db_session):
    """Sanity check: dataset has a negative-margin product and a high-return product."""
    await sync_marketplaces(db_session, as_of=AS_OF)
    products = (await db_session.execute(select(Product))).scalars().all()
    product_by_id = {p.id: p for p in products}
    listings = (await db_session.execute(select(ProductListing))).scalars().all()
    listing_to_product = {l.id: l.product_id for l in listings}

    # Sales (non-cancelled) and returns per product.
    rows = (
        await db_session.execute(
            select(
                SalesOrderItem.listing_id,
                SalesOrderItem.quantity,
                SalesOrderItem.gross_amount_minor,
                SalesOrder.status,
            ).join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        )
    ).all()
    gross_by_product: dict = {}
    units_by_product: dict = {}
    for listing_id, quantity, gross, status in rows:
        if status == "cancelled":
            continue
        product_id = listing_to_product[listing_id]
        gross_by_product[product_id] = gross_by_product.get(product_id, 0) + gross
        units_by_product[product_id] = units_by_product.get(product_id, 0) + quantity

    returns = (await db_session.execute(select(SalesReturn))).scalars().all()
    returned_units_by_product: dict = {}
    for ret in returns:
        product_id = listing_to_product[ret.listing_id]
        returned_units_by_product[product_id] = (
            returned_units_by_product.get(product_id, 0) + ret.quantity
        )

    operations = (await db_session.execute(select(FinanceOperation))).scalars().all()
    fees_by_product: dict = {}
    for op in operations:
        if not op.affects_pnl or op.listing_id is None:
            continue
        product_id = listing_to_product[op.listing_id]
        fees_by_product[product_id] = fees_by_product.get(product_id, 0) - op.amount_minor

    # Every product has sales.
    assert set(gross_by_product) == set(product_by_id)

    # Return rate is high for at least one product.
    high_return_sku = None
    for product_id, product in product_by_id.items():
        units = units_by_product.get(product_id, 0)
        if units and returned_units_by_product.get(product_id, 0) / units > 0.25:
            high_return_sku = product.internal_sku
            break
    assert high_return_sku is not None

    # Simple margin proxy using latest weighted average cost per product.
    lines = (
        await db_session.execute(
            select(
                PurchaseReceiptLine.product_id,
                PurchaseReceiptLine.quantity,
                PurchaseReceiptLine.amount_base_minor,
            )
        )
    ).all()
    cost_by_product: dict = {}
    for product_id, quantity, amount in lines:
        q, a = cost_by_product.get(product_id, (0, 0))
        cost_by_product[product_id] = (q + quantity, a + amount)
    negative_margin = False
    for product_id in product_by_id:
        qty, amount = cost_by_product[product_id]
        avg_cost = Decimal(amount) / Decimal(qty)
        net_units = units_by_product[product_id] - returned_units_by_product.get(product_id, 0)
        cogs = int(avg_cost * net_units)
        contribution = (
            gross_by_product[product_id]
            - int(avg_cost * returned_units_by_product.get(product_id, 0))
            - cogs
            - fees_by_product.get(product_id, 0)
        )
        if contribution < 0:
            negative_margin = True
            break
    assert negative_margin
    await db_session.close()
