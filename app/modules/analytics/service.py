from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select, union
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Subquery

from app.models import (
    FinanceOperation,
    MarketplaceAccount,
    Product,
    ProductListing,
    PurchaseReceipt,
    PurchaseReceiptLine,
    SalesOrder,
    SalesOrderItem,
    SalesReturn,
    StockSnapshot,
)
from app.schemas.analytics import (
    DailyItemSchema,
    FeeBreakdownItemSchema,
    MarketplaceBreakdownItemSchema,
    PeriodSchema,
    ProductDetailResponse,
    ProductInfoSchema,
    ProductListItemSchema,
    ProductListResponse,
    ProductMetricsSchema,
)

try:
    MOSCOW_TZ = ZoneInfo("Europe/Moscow")
except ZoneInfoNotFoundError:  # pragma: no cover - Windows fallback when tzdata is absent
    MOSCOW_TZ = timezone(timedelta(hours=3), "Europe/Moscow")


class InvalidDateRangeError(ValueError):
    pass


class ProductNotFoundError(LookupError):
    pass


def today_moscow() -> date:
    return datetime.now(MOSCOW_TZ).date()


def resolve_date_range(
    date_from: date | None, date_to: date | None
) -> tuple[date, date]:
    today = today_moscow()
    resolved_from = date_from if date_from is not None else today - timedelta(days=29)
    resolved_to = date_to if date_to is not None else today
    if resolved_from > resolved_to:
        raise InvalidDateRangeError("date_from must be <= date_to")
    return resolved_from, resolved_to


def _end_of_day_exclusive_msk(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time.min, tzinfo=MOSCOW_TZ)


def _round_pct(numerator: int | Decimal, denominator: int | Decimal) -> float:
    if denominator == 0:
        return 0.0
    value = (
        Decimal(numerator) / Decimal(denominator) * Decimal(100)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(value)


def _cogs_minor(units_sold_net: int, avg_cost: Decimal) -> int:
    if units_sold_net == 0 or avg_cost == 0:
        return 0
    value = Decimal(units_sold_net) * avg_cost
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _turnover_days(stock_qty: int, units_sold_net: int, period_days: int) -> float | None:
    if units_sold_net <= 0:
        return None
    value = (
        Decimal(stock_qty) * Decimal(period_days) / Decimal(units_sold_net)
    ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(value)


def _apply_scope(
    stmt,
    account_id: UUID | None,
    marketplace: str | None,
    product_id: UUID | None,
):
    if account_id is not None:
        stmt = stmt.where(ProductListing.account_id == account_id)
    if marketplace is not None:
        stmt = stmt.where(MarketplaceAccount.marketplace == marketplace)
    if product_id is not None:
        stmt = stmt.where(ProductListing.product_id == product_id)
    return stmt


def _sales_subquery(
    date_from: date,
    date_to: date,
    account_id: UUID | None,
    marketplace: str | None,
    product_id: UUID | None = None,
) -> Subquery:
    stmt = (
        select(
            ProductListing.product_id.label("product_id"),
            ProductListing.account_id.label("account_id"),
            MarketplaceAccount.name.label("account_name"),
            MarketplaceAccount.marketplace.label("marketplace"),
            SalesOrder.business_date.label("business_date"),
            SalesOrderItem.quantity.label("quantity"),
            SalesOrderItem.gross_amount_minor.label("gross_amount_minor"),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .join(ProductListing, ProductListing.id == SalesOrderItem.listing_id)
        .join(MarketplaceAccount, MarketplaceAccount.id == ProductListing.account_id)
        .where(
            SalesOrder.status != "cancelled",
            SalesOrder.business_date >= date_from,
            SalesOrder.business_date <= date_to,
        )
    )
    stmt = _apply_scope(stmt, account_id, marketplace, product_id)
    return stmt.subquery("sales_activity")


def _returns_subquery(
    date_from: date,
    date_to: date,
    account_id: UUID | None,
    marketplace: str | None,
    product_id: UUID | None = None,
) -> Subquery:
    resolved_listing_id = func.coalesce(SalesReturn.listing_id, SalesOrderItem.listing_id)
    stmt = (
        select(
            ProductListing.product_id.label("product_id"),
            ProductListing.account_id.label("account_id"),
            MarketplaceAccount.name.label("account_name"),
            MarketplaceAccount.marketplace.label("marketplace"),
            SalesReturn.business_date.label("business_date"),
            SalesReturn.quantity.label("quantity"),
            SalesReturn.amount_minor.label("amount_minor"),
        )
        .select_from(SalesReturn)
        .outerjoin(SalesOrderItem, SalesOrderItem.id == SalesReturn.order_item_id)
        .join(ProductListing, ProductListing.id == resolved_listing_id)
        .join(MarketplaceAccount, MarketplaceAccount.id == ProductListing.account_id)
        .where(
            SalesReturn.business_date >= date_from,
            SalesReturn.business_date <= date_to,
        )
    )
    stmt = _apply_scope(stmt, account_id, marketplace, product_id)
    return stmt.subquery("returns_activity")


def _fees_subquery(
    date_from: date,
    date_to: date,
    account_id: UUID | None,
    marketplace: str | None,
    product_id: UUID | None = None,
) -> Subquery:
    stmt = (
        select(
            ProductListing.product_id.label("product_id"),
            ProductListing.account_id.label("account_id"),
            MarketplaceAccount.name.label("account_name"),
            MarketplaceAccount.marketplace.label("marketplace"),
            FinanceOperation.business_date.label("business_date"),
            FinanceOperation.category.label("category"),
            FinanceOperation.amount_minor.label("amount_minor"),
        )
        .select_from(FinanceOperation)
        .join(ProductListing, ProductListing.id == FinanceOperation.listing_id)
        .join(MarketplaceAccount, MarketplaceAccount.id == ProductListing.account_id)
        .where(
            FinanceOperation.affects_pnl.is_(True),
            FinanceOperation.category != "payout",
            FinanceOperation.listing_id.is_not(None),
            FinanceOperation.business_date >= date_from,
            FinanceOperation.business_date <= date_to,
        )
    )
    stmt = _apply_scope(stmt, account_id, marketplace, product_id)
    return stmt.subquery("fees_activity")


def _stock_latest_subquery(
    date_to: date,
    account_id: UUID | None,
    marketplace: str | None,
    product_id: UUID | None = None,
) -> Subquery:
    stmt = (
        select(
            StockSnapshot.warehouse_id.label("warehouse_id"),
            StockSnapshot.listing_id.label("listing_id"),
            StockSnapshot.quantity.label("quantity"),
            ProductListing.product_id.label("product_id"),
            ProductListing.account_id.label("account_id"),
            MarketplaceAccount.name.label("account_name"),
            MarketplaceAccount.marketplace.label("marketplace"),
        )
        .select_from(StockSnapshot)
        .join(ProductListing, ProductListing.id == StockSnapshot.listing_id)
        .join(MarketplaceAccount, MarketplaceAccount.id == ProductListing.account_id)
        .where(StockSnapshot.snapshot_date <= date_to)
    )
    stmt = _apply_scope(stmt, account_id, marketplace, product_id)
    stmt = stmt.ext(
        distinct_on(StockSnapshot.warehouse_id, StockSnapshot.listing_id)
    ).order_by(
        StockSnapshot.warehouse_id,
        StockSnapshot.listing_id,
        StockSnapshot.snapshot_date.desc(),
    )
    return stmt.subquery("stock_latest")


async def _sales_totals_by_product(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, tuple[int, int]]:
    stmt = (
        select(
            sub.c.product_id,
            func.coalesce(func.sum(sub.c.gross_amount_minor), 0).label("gross"),
            func.coalesce(func.sum(sub.c.quantity), 0).label("units"),
        )
        .group_by(sub.c.product_id)
    )
    rows = (await session.execute(stmt)).all()
    return {row.product_id: (int(row.gross), int(row.units)) for row in rows}


async def _returns_totals_by_product(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, tuple[int, int]]:
    stmt = (
        select(
            sub.c.product_id,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
            func.coalesce(func.sum(sub.c.quantity), 0).label("units"),
        )
        .group_by(sub.c.product_id)
    )
    rows = (await session.execute(stmt)).all()
    return {row.product_id: (int(row.amount), int(row.units)) for row in rows}


async def _fees_totals_by_product(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, int]:
    stmt = (
        select(
            sub.c.product_id,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
        )
        .group_by(sub.c.product_id)
    )
    rows = (await session.execute(stmt)).all()
    return {row.product_id: int(-Decimal(row.amount)) for row in rows}


async def _stock_totals_by_product(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, int]:
    stmt = (
        select(
            sub.c.product_id,
            func.coalesce(func.sum(sub.c.quantity), 0).label("quantity"),
        )
        .group_by(sub.c.product_id)
    )
    rows = (await session.execute(stmt)).all()
    return {row.product_id: int(row.quantity) for row in rows}


async def _product_average_costs(
    session: AsyncSession, date_to: date, product_id: UUID | None = None
) -> dict[UUID, Decimal]:
    end_exclusive = _end_of_day_exclusive_msk(date_to)
    stmt = (
        select(
            PurchaseReceiptLine.product_id.label("product_id"),
            func.sum(PurchaseReceiptLine.amount_base_minor).label("amount"),
            func.sum(PurchaseReceiptLine.quantity).label("quantity"),
        )
        .select_from(PurchaseReceiptLine)
        .join(PurchaseReceipt, PurchaseReceipt.id == PurchaseReceiptLine.receipt_id)
        .where(PurchaseReceipt.received_at < end_exclusive)
    )
    if product_id is not None:
        stmt = stmt.where(PurchaseReceiptLine.product_id == product_id)
    stmt = stmt.group_by(PurchaseReceiptLine.product_id)
    rows = (await session.execute(stmt)).all()

    result: dict[UUID, Decimal] = {}
    for row in rows:
        quantity = int(row.quantity or 0)
        if quantity == 0:
            result[row.product_id] = Decimal(0)
        else:
            result[row.product_id] = Decimal(row.amount) / Decimal(quantity)
    return result


async def _product_marketplaces(
    session: AsyncSession,
    sales_sub: Subquery,
    returns_sub: Subquery,
    fees_sub: Subquery,
    stock_sub: Subquery,
) -> dict[UUID, set[str]]:
    stmt = union(
        select(sales_sub.c.product_id, sales_sub.c.marketplace),
        select(returns_sub.c.product_id, returns_sub.c.marketplace),
        select(fees_sub.c.product_id, fees_sub.c.marketplace),
        select(stock_sub.c.product_id, stock_sub.c.marketplace),
    )
    rows = (await session.execute(stmt)).all()
    result: dict[UUID, set[str]] = {}
    for product_id, marketplace in rows:
        result.setdefault(product_id, set()).add(marketplace)
    return result


def _build_metrics(
    *,
    gross_revenue_minor: int,
    returns_minor: int,
    units_sold_gross: int,
    units_returned: int,
    marketplace_fees_minor: int,
    stock_qty: int,
    avg_cost: Decimal,
    period_days: int,
) -> ProductMetricsSchema:
    net_revenue_minor = gross_revenue_minor - returns_minor
    units_sold_net = units_sold_gross - units_returned
    cogs_minor = _cogs_minor(units_sold_net, avg_cost)
    contribution_profit_minor = (
        net_revenue_minor - cogs_minor - marketplace_fees_minor
    )
    return ProductMetricsSchema(
        gross_revenue_minor=gross_revenue_minor,
        returns_minor=returns_minor,
        net_revenue_minor=net_revenue_minor,
        cogs_minor=cogs_minor,
        marketplace_fees_minor=marketplace_fees_minor,
        contribution_profit_minor=contribution_profit_minor,
        margin_pct=_round_pct(contribution_profit_minor, net_revenue_minor),
        units_sold_gross=units_sold_gross,
        units_returned=units_returned,
        units_sold_net=units_sold_net,
        return_rate_pct=_round_pct(units_returned, units_sold_gross),
        stock_qty=stock_qty,
        turnover_days=_turnover_days(stock_qty, units_sold_net, period_days),
    )


def _build_marketplace_metrics(
    *,
    gross_revenue_minor: int,
    returns_minor: int,
    units_sold_gross: int,
    units_returned: int,
    marketplace_fees_minor: int,
    avg_cost: Decimal,
) -> dict[str, int | float]:
    net_revenue_minor = gross_revenue_minor - returns_minor
    units_sold_net = units_sold_gross - units_returned
    cogs_minor = _cogs_minor(units_sold_net, avg_cost)
    contribution_profit_minor = (
        net_revenue_minor - cogs_minor - marketplace_fees_minor
    )
    return {
        "gross_revenue_minor": gross_revenue_minor,
        "returns_minor": returns_minor,
        "net_revenue_minor": net_revenue_minor,
        "cogs_minor": cogs_minor,
        "marketplace_fees_minor": marketplace_fees_minor,
        "contribution_profit_minor": contribution_profit_minor,
        "margin_pct": _round_pct(contribution_profit_minor, net_revenue_minor),
        "units_sold_gross": units_sold_gross,
        "units_returned": units_returned,
        "units_sold_net": units_sold_net,
        "return_rate_pct": _round_pct(units_returned, units_sold_gross),
    }


def _sort_items(
    items: list[ProductListItemSchema], sort: str, order: str
) -> list[ProductListItemSchema]:
    non_null = [item for item in items if getattr(item, sort) is not None]
    nulls = [item for item in items if getattr(item, sort) is None]
    non_null.sort(
        key=lambda item: (getattr(item, sort), item.internal_sku, str(item.product_id)),
        reverse=(order == "desc"),
    )
    nulls.sort(key=lambda item: (item.internal_sku, str(item.product_id)))
    return non_null + nulls


async def get_products_analytics(
    session: AsyncSession,
    *,
    date_from: date | None,
    date_to: date | None,
    account_id: UUID | None = None,
    marketplace: str | None = None,
    sort: str = "contribution_profit_minor",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> ProductListResponse:
    resolved_from, resolved_to = resolve_date_range(date_from, date_to)
    period_days = (resolved_to - resolved_from).days + 1

    sales_sub = _sales_subquery(
        resolved_from, resolved_to, account_id, marketplace
    )
    returns_sub = _returns_subquery(
        resolved_from, resolved_to, account_id, marketplace
    )
    fees_sub = _fees_subquery(
        resolved_from, resolved_to, account_id, marketplace
    )
    stock_sub = _stock_latest_subquery(resolved_to, account_id, marketplace)

    sales = await _sales_totals_by_product(session, sales_sub)
    returns = await _returns_totals_by_product(session, returns_sub)
    fees = await _fees_totals_by_product(session, fees_sub)
    stock = await _stock_totals_by_product(session, stock_sub)
    costs = await _product_average_costs(session, resolved_to)
    marketplaces_map = await _product_marketplaces(
        session, sales_sub, returns_sub, fees_sub, stock_sub
    )

    product_ids = set(sales) | set(returns) | set(stock)
    items: list[ProductListItemSchema] = []
    if product_ids:
        products = (
            await session.execute(select(Product).where(Product.id.in_(product_ids)))
        ).scalars().all()
        for product in products:
            pid = product.id
            gross, units_gross = sales.get(pid, (0, 0))
            returns_minor, units_returned = returns.get(pid, (0, 0))
            fees_minor = fees.get(pid, 0)
            stock_qty = stock.get(pid, 0)
            avg_cost = costs.get(pid, Decimal(0))

            metrics = _build_metrics(
                gross_revenue_minor=gross,
                returns_minor=returns_minor,
                units_sold_gross=units_gross,
                units_returned=units_returned,
                marketplace_fees_minor=fees_minor,
                stock_qty=stock_qty,
                avg_cost=avg_cost,
                period_days=period_days,
            )
            items.append(
                ProductListItemSchema(
                    product_id=pid,
                    internal_sku=product.internal_sku,
                    product_name=product.name,
                    brand=product.brand,
                    category=product.category,
                    marketplaces=sorted(marketplaces_map.get(pid, set())),
                    **metrics.model_dump(),
                )
            )

    sorted_items = _sort_items(items, sort, order)
    total = len(sorted_items)
    page = sorted_items[offset : offset + limit]
    return ProductListResponse(
        period=PeriodSchema(date_from=resolved_from, date_to=resolved_to),
        currency="RUB",
        items=page,
        total=total,
    )


async def _sales_by_account(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, tuple[str, str, int, int]]:
    stmt = (
        select(
            sub.c.account_id,
            sub.c.marketplace,
            sub.c.account_name,
            func.coalesce(func.sum(sub.c.gross_amount_minor), 0).label("gross"),
            func.coalesce(func.sum(sub.c.quantity), 0).label("units"),
        )
        .group_by(sub.c.account_id, sub.c.marketplace, sub.c.account_name)
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.account_id: (
            row.marketplace,
            row.account_name,
            int(row.gross),
            int(row.units),
        )
        for row in rows
    }


async def _returns_by_account(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, tuple[str, str, int, int]]:
    stmt = (
        select(
            sub.c.account_id,
            sub.c.marketplace,
            sub.c.account_name,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
            func.coalesce(func.sum(sub.c.quantity), 0).label("units"),
        )
        .group_by(sub.c.account_id, sub.c.marketplace, sub.c.account_name)
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.account_id: (
            row.marketplace,
            row.account_name,
            int(row.amount),
            int(row.units),
        )
        for row in rows
    }


async def _fees_by_account(
    session: AsyncSession, sub: Subquery
) -> dict[UUID, tuple[str, str, int]]:
    stmt = (
        select(
            sub.c.account_id,
            sub.c.marketplace,
            sub.c.account_name,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
        )
        .group_by(sub.c.account_id, sub.c.marketplace, sub.c.account_name)
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.account_id: (
            row.marketplace,
            row.account_name,
            int(-Decimal(row.amount)),
        )
        for row in rows
    }


async def _sales_by_date(
    session: AsyncSession, sub: Subquery
) -> dict[date, tuple[int, int]]:
    stmt = (
        select(
            sub.c.business_date,
            func.coalesce(func.sum(sub.c.gross_amount_minor), 0).label("gross"),
            func.coalesce(func.sum(sub.c.quantity), 0).label("units"),
        )
        .group_by(sub.c.business_date)
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.business_date: (int(row.gross), int(row.units)) for row in rows
    }


async def _returns_by_date(
    session: AsyncSession, sub: Subquery
) -> dict[date, tuple[int, int]]:
    stmt = (
        select(
            sub.c.business_date,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
            func.coalesce(func.sum(sub.c.quantity), 0).label("units"),
        )
        .group_by(sub.c.business_date)
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.business_date: (int(row.amount), int(row.units)) for row in rows
    }


async def _fees_by_date(
    session: AsyncSession, sub: Subquery
) -> dict[date, int]:
    stmt = (
        select(
            sub.c.business_date,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
        )
        .group_by(sub.c.business_date)
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.business_date: int(-Decimal(row.amount)) for row in rows
    }


async def _fees_by_category(
    session: AsyncSession, sub: Subquery
) -> list[FeeBreakdownItemSchema]:
    stmt = (
        select(
            sub.c.category,
            func.coalesce(func.sum(sub.c.amount_minor), 0).label("amount"),
        )
        .group_by(sub.c.category)
    )
    rows = (await session.execute(stmt)).all()
    items = [
        FeeBreakdownItemSchema(
            category=row.category, amount_minor=int(-Decimal(row.amount))
        )
        for row in rows
    ]
    items = [item for item in items if item.amount_minor != 0]
    items.sort(key=lambda item: (-item.amount_minor, item.category))
    return items


async def get_product_analytics(
    session: AsyncSession,
    product_id: UUID,
    *,
    date_from: date | None,
    date_to: date | None,
    account_id: UUID | None = None,
    marketplace: str | None = None,
) -> ProductDetailResponse:
    resolved_from, resolved_to = resolve_date_range(date_from, date_to)
    product = await session.get(Product, product_id)
    if product is None:
        raise ProductNotFoundError(product_id)

    period_days = (resolved_to - resolved_from).days + 1

    sales_sub = _sales_subquery(
        resolved_from, resolved_to, account_id, marketplace, product_id
    )
    returns_sub = _returns_subquery(
        resolved_from, resolved_to, account_id, marketplace, product_id
    )
    fees_sub = _fees_subquery(
        resolved_from, resolved_to, account_id, marketplace, product_id
    )
    stock_sub = _stock_latest_subquery(
        resolved_to, account_id, marketplace, product_id
    )

    sales = await _sales_totals_by_product(session, sales_sub)
    returns = await _returns_totals_by_product(session, returns_sub)
    fees = await _fees_totals_by_product(session, fees_sub)
    stock = await _stock_totals_by_product(session, stock_sub)
    costs = await _product_average_costs(session, resolved_to, product_id)

    gross, units_gross = sales.get(product_id, (0, 0))
    returns_minor, units_returned = returns.get(product_id, (0, 0))
    fees_minor = fees.get(product_id, 0)
    stock_qty = stock.get(product_id, 0)
    avg_cost = costs.get(product_id, Decimal(0))

    summary = _build_metrics(
        gross_revenue_minor=gross,
        returns_minor=returns_minor,
        units_sold_gross=units_gross,
        units_returned=units_returned,
        marketplace_fees_minor=fees_minor,
        stock_qty=stock_qty,
        avg_cost=avg_cost,
        period_days=period_days,
    )

    sales_acct = await _sales_by_account(session, sales_sub)
    returns_acct = await _returns_by_account(session, returns_sub)
    fees_acct = await _fees_by_account(session, fees_sub)

    by_marketplace: list[MarketplaceBreakdownItemSchema] = []
    for aid in sorted(
        set(sales_acct) | set(returns_acct) | set(fees_acct), key=str
    ):
        if aid in sales_acct:
            market, account_name, a_gross, a_units_gross = sales_acct[aid]
        else:
            # Any activity source carries account metadata from the same account row.
            meta = returns_acct.get(aid) or fees_acct.get(aid)
            assert meta is not None
            market, account_name = meta[0], meta[1]
            a_gross, a_units_gross = 0, 0
        if aid in returns_acct:
            a_returns, a_units_returned = returns_acct[aid][2], returns_acct[aid][3]
        else:
            a_returns, a_units_returned = 0, 0
        a_fees = fees_acct[aid][2] if aid in fees_acct else 0
        metrics = _build_marketplace_metrics(
            gross_revenue_minor=a_gross,
            returns_minor=a_returns,
            units_sold_gross=a_units_gross,
            units_returned=a_units_returned,
            marketplace_fees_minor=a_fees,
            avg_cost=avg_cost,
        )
        by_marketplace.append(
            MarketplaceBreakdownItemSchema(
                marketplace=market,
                account_id=aid,
                account_name=account_name,
                **metrics,
            )
        )
    by_marketplace.sort(
        key=lambda item: (item.marketplace, item.account_name, str(item.account_id))
    )

    sales_day = await _sales_by_date(session, sales_sub)
    returns_day = await _returns_by_date(session, returns_sub)
    fees_day = await _fees_by_date(session, fees_sub)

    daily: list[DailyItemSchema] = []
    for day in sorted(set(sales_day) | set(returns_day) | set(fees_day)):
        d_gross, d_units_gross = sales_day.get(day, (0, 0))
        d_returns, d_units_returned = returns_day.get(day, (0, 0))
        d_fees = fees_day.get(day, 0)
        d_net = d_gross - d_returns
        d_units_net = d_units_gross - d_units_returned
        d_cogs = _cogs_minor(d_units_net, avg_cost)
        daily.append(
            DailyItemSchema(
                date=day,
                gross_revenue_minor=d_gross,
                returns_minor=d_returns,
                net_revenue_minor=d_net,
                cogs_minor=d_cogs,
                marketplace_fees_minor=d_fees,
                contribution_profit_minor=d_net - d_cogs - d_fees,
                units_sold_net=d_units_net,
            )
        )

    fee_breakdown = await _fees_by_category(session, fees_sub)

    return ProductDetailResponse(
        product=ProductInfoSchema(
            id=product.id,
            internal_sku=product.internal_sku,
            name=product.name,
            brand=product.brand,
            category=product.category,
        ),
        period=PeriodSchema(date_from=resolved_from, date_to=resolved_to),
        currency="RUB",
        summary=summary,
        by_marketplace=by_marketplace,
        daily=daily,
        fee_breakdown=fee_breakdown,
    )
