from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.adapters import build_mock_adapter
from app.integrations.base import MarketplaceAdapter
from app.integrations.catalog import all_listings, load_catalog
from app.integrations.timeutils import moscow_today, parse_iso_datetime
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

RAW_BATCH_SIZE = 400


@dataclass
class SyncRunResult:
    sync_run_id: UUID
    account_id: UUID
    marketplace: str
    status: str
    stats: dict[str, int] = field(default_factory=dict)
    error_text: str | None = None


@dataclass
class BootstrapContext:
    organization_id: UUID
    accounts: dict[str, MarketplaceAccount]
    product_ids: dict[str, UUID]
    listing_ids: dict[tuple[str, str], UUID]
    supplier_ids: dict[str, UUID]
    warehouse_ids: dict[str, UUID]


def canonical_json(payload: Any) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def payload_checksum(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------- upserts
async def _upsert_products(
    session: AsyncSession, organization_id: UUID, products: list[dict[str, Any]]
) -> dict[str, UUID]:
    if not products:
        return {}
    rows = [
        {
            "id": uuid4(),
            "organization_id": organization_id,
            "internal_sku": product["internal_sku"],
            "name": product["name"],
            "brand": product.get("brand"),
            "category": product.get("category"),
            "status": product.get("status", "active"),
        }
        for product in products
    ]
    stmt = pg_insert(Product).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_products_org_sku",
        set_={
            "name": stmt.excluded.name,
            "brand": stmt.excluded.brand,
            "category": stmt.excluded.category,
            "status": stmt.excluded.status,
            "updated_at": func.now(),
        },
    ).returning(Product.internal_sku, Product.id)
    result = await session.execute(stmt)
    return {sku: product_id for sku, product_id in result.all()}


async def _upsert_listings(
    session: AsyncSession,
    account_id: UUID,
    listings: list[dict[str, Any]],
    product_ids: dict[str, UUID],
) -> dict[str, UUID]:
    rows = []
    for listing in listings:
        product_id = product_ids.get(listing["product_internal_sku"])
        if product_id is None:
            continue
        rows.append(
            {
                "id": uuid4(),
                "product_id": product_id,
                "account_id": account_id,
                "external_sku": listing["external_sku"],
                "external_product_id": listing.get("external_product_id"),
                "barcode": listing.get("barcode"),
                "status": listing.get("status", "active"),
            }
        )
    if not rows:
        return {}
    stmt = pg_insert(ProductListing).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_product_listings_account_sku",
        set_={
            "product_id": stmt.excluded.product_id,
            "external_product_id": stmt.excluded.external_product_id,
            "barcode": stmt.excluded.barcode,
            "status": stmt.excluded.status,
            "updated_at": func.now(),
        },
    ).returning(ProductListing.external_sku, ProductListing.id)
    result = await session.execute(stmt)
    return {external_sku: listing_id for external_sku, listing_id in result.all()}


# ------------------------------------------------------------------- bootstrap
async def bootstrap_catalog(session: AsyncSession) -> BootstrapContext:
    catalog = load_catalog()
    org_name = catalog["organization"]["name"]
    organization = (
        await session.execute(select(Organization).where(Organization.name == org_name))
    ).scalars().first()
    if organization is None:
        organization = Organization(id=uuid4(), name=org_name)
        session.add(organization)
        await session.flush()

    accounts: dict[str, MarketplaceAccount] = {}
    for config in catalog["accounts"]:
        account = (
            await session.execute(
                select(MarketplaceAccount).where(
                    MarketplaceAccount.organization_id == organization.id,
                    MarketplaceAccount.marketplace == config["marketplace"],
                    MarketplaceAccount.external_account_id == config["external_account_id"],
                )
            )
        ).scalars().first()
        if account is None:
            account = MarketplaceAccount(
                id=uuid4(),
                organization_id=organization.id,
                marketplace=config["marketplace"],
                name=config["name"],
                external_account_id=config["external_account_id"],
                currency=config.get("currency", "RUB"),
                timezone=config.get("timezone", "Europe/Moscow"),
                is_active=True,
            )
            session.add(account)
            await session.flush()
        else:
            account.name = config["name"]
            account.currency = config.get("currency", "RUB")
            account.timezone = config.get("timezone", "Europe/Moscow")
            account.is_active = True
        accounts[config["marketplace"]] = account

    supplier_ids: dict[str, UUID] = {}
    for supplier_name in catalog["suppliers"]:
        supplier = (
            await session.execute(
                select(Supplier).where(
                    Supplier.organization_id == organization.id,
                    Supplier.name == supplier_name,
                )
            )
        ).scalars().first()
        if supplier is None:
            supplier = Supplier(
                id=uuid4(),
                organization_id=organization.id,
                name=supplier_name,
                currency="RUB",
            )
            session.add(supplier)
            await session.flush()
        supplier_ids[supplier_name] = supplier.id

    warehouse_ids: dict[str, UUID] = {}
    for config in catalog["warehouses"]:
        warehouse = (
            await session.execute(
                select(Warehouse).where(
                    Warehouse.organization_id == organization.id,
                    Warehouse.name == config["name"],
                )
            )
        ).scalars().first()
        if warehouse is None:
            warehouse = Warehouse(
                id=uuid4(),
                organization_id=organization.id,
                name=config["name"],
                type=config.get("type", "own"),
            )
            session.add(warehouse)
            await session.flush()
        else:
            warehouse.type = config.get("type", warehouse.type)
        warehouse_ids[config["key"]] = warehouse.id

    product_ids = await _upsert_products(session, organization.id, catalog["products"])

    listing_ids: dict[tuple[str, str], UUID] = {}
    listings_by_marketplace: dict[str, list[dict[str, Any]]] = {}
    for listing in all_listings():
        listings_by_marketplace.setdefault(listing["marketplace"], []).append(listing)
    for marketplace, listings in listings_by_marketplace.items():
        account = accounts.get(marketplace)
        if account is None:
            continue
        upserted = await _upsert_listings(session, account.id, listings, product_ids)
        for external_sku, listing_id in upserted.items():
            listing_ids[(marketplace, external_sku)] = listing_id
    await session.flush()

    return BootstrapContext(
        organization_id=organization.id,
        accounts=accounts,
        product_ids=product_ids,
        listing_ids=listing_ids,
        supplier_ids=supplier_ids,
        warehouse_ids=warehouse_ids,
    )


# --------------------------------------------------------------- raw event sink
async def _store_raw_events(
    session: AsyncSession,
    account_id: UUID,
    sync_run_id: UUID,
    specs: list[tuple[str, str, dict[str, Any]]],
) -> dict[tuple[str, str], UUID]:
    now = datetime.now(timezone.utc)
    raw_ids: dict[tuple[str, str], UUID] = {}
    rows: list[dict[str, Any]] = []
    for entity_type, external_id, payload in specs:
        rows.append(
            {
                "id": uuid4(),
                "account_id": account_id,
                "sync_run_id": sync_run_id,
                "entity_type": entity_type,
                "external_id": external_id,
                "payload": payload,
                "checksum": payload_checksum(payload),
                "fetched_at": now,
                "processed_at": now,
            }
        )
    for start in range(0, len(rows), RAW_BATCH_SIZE):
        chunk = rows[start : start + RAW_BATCH_SIZE]
        stmt = pg_insert(RawMarketplaceEvent).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_raw_events_account_entity_external_checksum",
            set_={
                "processed_at": stmt.excluded.processed_at,
                "sync_run_id": stmt.excluded.sync_run_id,
                "updated_at": func.now(),
            },
        ).returning(
            RawMarketplaceEvent.id,
            RawMarketplaceEvent.entity_type,
            RawMarketplaceEvent.external_id,
        )
        result = await session.execute(stmt)
        for raw_id, entity_type, external_id in result.all():
            raw_ids[(entity_type, external_id)] = raw_id
    return raw_ids


# -------------------------------------------------------------- normalization
async def _upsert_orders(
    session: AsyncSession, account_id: UUID, orders: list[dict[str, Any]]
) -> dict[str, UUID]:
    if not orders:
        return {}
    rows = [
        {
            "id": uuid4(),
            "account_id": account_id,
            "external_order_id": order["external_order_id"],
            "ordered_at": parse_iso_datetime(order["ordered_at"]),
            "business_date": date.fromisoformat(order["business_date"]),
            "status": order.get("status", "delivered"),
            "currency": order.get("currency", "RUB"),
            "total_amount_minor": int(order.get("total_amount_minor", 0)),
        }
        for order in orders
    ]
    stmt = pg_insert(SalesOrder).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_sales_orders_account_external",
        set_={
            "ordered_at": stmt.excluded.ordered_at,
            "business_date": stmt.excluded.business_date,
            "status": stmt.excluded.status,
            "currency": stmt.excluded.currency,
            "total_amount_minor": stmt.excluded.total_amount_minor,
            "updated_at": func.now(),
        },
    ).returning(SalesOrder.external_order_id, SalesOrder.id)
    result = await session.execute(stmt)
    return {external_id: order_id for external_id, order_id in result.all()}


async def _upsert_order_items(
    session: AsyncSession,
    orders: list[dict[str, Any]],
    order_ids: dict[str, UUID],
    listing_ids: dict[str, UUID],
    raw_ids: dict[tuple[str, str], UUID],
) -> tuple[dict[tuple[str, str], UUID], int]:
    all_order_ids = list(order_ids.values())
    existing_items: dict[tuple[UUID, UUID], SalesOrderItem] = {}
    if all_order_ids:
        result = await session.execute(
            select(SalesOrderItem).where(SalesOrderItem.order_id.in_(all_order_ids))
        )
        for item in result.scalars().all():
            existing_items[(item.order_id, item.listing_id)] = item

    item_ids: dict[tuple[str, str], UUID] = {}
    processed = 0
    for order in orders:
        order_id = order_ids[order["external_order_id"]]
        for item in order["items"]:
            listing_id = listing_ids.get(item["listing_external_sku"])
            if listing_id is None:
                continue
            item_external_id = f"{order['external_order_id']}:{item['listing_external_sku']}"
            raw_id = raw_ids.get(("order_item", item_external_id))
            existing = existing_items.get((order_id, listing_id))
            if existing is not None:
                item_id = existing.id
                existing.quantity = int(item["quantity"])
                existing.unit_price_minor = int(item["unit_price_minor"])
                existing.discount_minor = int(item.get("discount_minor", 0))
                existing.gross_amount_minor = int(item["gross_amount_minor"])
                existing.currency = item.get("currency", order.get("currency", "RUB"))
                existing.raw_event_id = raw_id
            else:
                item_id = uuid4()
                existing = SalesOrderItem(
                    id=item_id,
                    order_id=order_id,
                    listing_id=listing_id,
                    quantity=int(item["quantity"]),
                    unit_price_minor=int(item["unit_price_minor"]),
                    discount_minor=int(item.get("discount_minor", 0)),
                    gross_amount_minor=int(item["gross_amount_minor"]),
                    currency=item.get("currency", order.get("currency", "RUB")),
                    raw_event_id=raw_id,
                )
                session.add(existing)
                existing_items[(order_id, listing_id)] = existing
            item_ids[(order["external_order_id"], item["listing_external_sku"])] = item_id
            processed += 1
    await session.flush()
    return item_ids, processed


async def _upsert_returns(
    session: AsyncSession,
    account_id: UUID,
    returns: list[dict[str, Any]],
    listing_ids: dict[str, UUID],
    item_ids: dict[tuple[str, str], UUID],
    raw_ids: dict[tuple[str, str], UUID],
) -> None:
    if not returns:
        return
    rows = []
    for ret in returns:
        rows.append(
            {
                "id": uuid4(),
                "account_id": account_id,
                "order_item_id": item_ids.get(
                    (ret["order_external_id"], ret["listing_external_sku"])
                ),
                "listing_id": listing_ids.get(ret["listing_external_sku"]),
                "external_return_id": ret["external_return_id"],
                "returned_at": parse_iso_datetime(ret["returned_at"]),
                "business_date": date.fromisoformat(ret["business_date"]),
                "quantity": int(ret.get("quantity", 1)),
                "amount_minor": int(ret.get("amount_minor", 0)),
                "reason": ret.get("reason"),
                "raw_event_id": raw_ids.get(("return", ret["external_return_id"])),
            }
        )
    stmt = pg_insert(SalesReturn).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_sales_returns_account_external",
        set_={
            "order_item_id": stmt.excluded.order_item_id,
            "listing_id": stmt.excluded.listing_id,
            "returned_at": stmt.excluded.returned_at,
            "business_date": stmt.excluded.business_date,
            "quantity": stmt.excluded.quantity,
            "amount_minor": stmt.excluded.amount_minor,
            "reason": stmt.excluded.reason,
            "raw_event_id": stmt.excluded.raw_event_id,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)


async def _upsert_finance_operations(
    session: AsyncSession,
    account_id: UUID,
    operations: list[dict[str, Any]],
    order_ids: dict[str, UUID],
    listing_ids: dict[str, UUID],
    raw_ids: dict[tuple[str, str], UUID],
) -> None:
    if not operations:
        return
    rows = []
    for op in operations:
        order_external_id = op.get("order_external_id")
        listing_external_sku = op.get("listing_external_sku")
        rows.append(
            {
                "id": uuid4(),
                "account_id": account_id,
                "related_order_id": (
                    order_ids.get(order_external_id) if order_external_id else None
                ),
                "listing_id": (
                    listing_ids.get(listing_external_sku) if listing_external_sku else None
                ),
                "external_id": op["external_id"],
                "category": op["category"],
                "occurred_at": parse_iso_datetime(op["occurred_at"]),
                "business_date": date.fromisoformat(op["business_date"]),
                "amount_minor": int(op["amount_minor"]),
                "currency": op.get("currency", "RUB"),
                "affects_pnl": bool(op.get("affects_pnl", True)),
                "raw_event_id": raw_ids.get(("finance_operation", op["external_id"])),
            }
        )
    stmt = pg_insert(FinanceOperation).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_finance_operations_account_external",
        set_={
            "related_order_id": stmt.excluded.related_order_id,
            "listing_id": stmt.excluded.listing_id,
            "category": stmt.excluded.category,
            "occurred_at": stmt.excluded.occurred_at,
            "business_date": stmt.excluded.business_date,
            "amount_minor": stmt.excluded.amount_minor,
            "currency": stmt.excluded.currency,
            "affects_pnl": stmt.excluded.affects_pnl,
            "raw_event_id": stmt.excluded.raw_event_id,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)


async def _upsert_stock_snapshots(
    session: AsyncSession,
    snapshots: list[dict[str, Any]],
    warehouse_ids: dict[str, UUID],
    listing_ids: dict[str, UUID],
) -> int:
    rows = []
    for snapshot in snapshots:
        warehouse_id = warehouse_ids.get(snapshot["warehouse_key"])
        listing_id = listing_ids.get(snapshot["listing_external_sku"])
        if warehouse_id is None or listing_id is None:
            continue
        rows.append(
            {
                "id": uuid4(),
                "warehouse_id": warehouse_id,
                "listing_id": listing_id,
                "snapshot_date": date.fromisoformat(snapshot["snapshot_date"]),
                "quantity": int(snapshot["quantity"]),
                "reserved_qty": int(snapshot.get("reserved_qty", 0)),
                "in_transit_qty": int(snapshot.get("in_transit_qty", 0)),
            }
        )
    if not rows:
        return 0
    for start in range(0, len(rows), RAW_BATCH_SIZE):
        chunk = rows[start : start + RAW_BATCH_SIZE]
        stmt = pg_insert(StockSnapshot).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_stock_snapshots_wh_listing_date",
            set_={
                "quantity": stmt.excluded.quantity,
                "reserved_qty": stmt.excluded.reserved_qty,
                "in_transit_qty": stmt.excluded.in_transit_qty,
                "updated_at": func.now(),
            },
        )
        await session.execute(stmt)
    return len(rows)


async def _upsert_purchase_receipts(
    session: AsyncSession,
    organization_id: UUID,
    receipts: list[dict[str, Any]],
    supplier_ids: dict[str, UUID],
    product_ids: dict[str, UUID],
) -> tuple[int, int]:
    if not receipts:
        return 0, 0
    document_nos = [receipt["document_no"] for receipt in receipts]
    existing_receipts = (
        await session.execute(
            select(PurchaseReceipt).where(
                PurchaseReceipt.organization_id == organization_id,
                PurchaseReceipt.document_no.in_(document_nos),
            )
        )
    ).scalars().all()
    receipt_by_doc = {receipt.document_no: receipt for receipt in existing_receipts}
    for data in receipts:
        supplier_id = supplier_ids.get(data["supplier_name"])
        if supplier_id is None:
            continue
        receipt = receipt_by_doc.get(data["document_no"])
        received_at = parse_iso_datetime(data["received_at"])
        exchange_rate = Decimal(str(data.get("exchange_rate", "1")))
        if receipt is None:
            receipt = PurchaseReceipt(
                id=uuid4(),
                organization_id=organization_id,
                supplier_id=supplier_id,
                document_no=data["document_no"],
                received_at=received_at,
                currency=data.get("currency", "RUB"),
                exchange_rate=exchange_rate,
                status=data.get("status", "posted"),
            )
            session.add(receipt)
            receipt_by_doc[data["document_no"]] = receipt
        else:
            receipt.supplier_id = supplier_id
            receipt.received_at = received_at
            receipt.currency = data.get("currency", "RUB")
            receipt.exchange_rate = exchange_rate
            receipt.status = data.get("status", "posted")
    await session.flush()

    receipt_ids = [receipt_by_doc[d["document_no"]].id for d in receipts if d["document_no"] in receipt_by_doc]
    existing_lines: dict[tuple[UUID, UUID], PurchaseReceiptLine] = {}
    if receipt_ids:
        result = await session.execute(
            select(PurchaseReceiptLine).where(
                PurchaseReceiptLine.receipt_id.in_(receipt_ids)
            )
        )
        for line in result.scalars().all():
            existing_lines[(line.receipt_id, line.product_id)] = line

    lines_count = 0
    for data in receipts:
        receipt = receipt_by_doc.get(data["document_no"])
        if receipt is None:
            continue
        for line_data in data.get("lines", []):
            product_id = product_ids.get(line_data["product_internal_sku"])
            if product_id is None:
                continue
            existing = existing_lines.get((receipt.id, product_id))
            quantity = int(line_data["quantity"])
            unit_cost = int(line_data["unit_cost_minor"])
            amount_base = int(
                line_data.get(
                    "amount_base_minor",
                    int(Decimal(str(quantity)) * Decimal(str(unit_cost)) * Decimal(str(data.get("exchange_rate", "1")))),
                )
            )
            if existing is not None:
                existing.quantity = quantity
                existing.unit_cost_minor = unit_cost
                existing.currency = line_data.get("currency", "RUB")
                existing.amount_base_minor = amount_base
            else:
                new_line = PurchaseReceiptLine(
                    id=uuid4(),
                    receipt_id=receipt.id,
                    product_id=product_id,
                    quantity=quantity,
                    unit_cost_minor=unit_cost,
                    currency=line_data.get("currency", "RUB"),
                    amount_base_minor=amount_base,
                )
                session.add(new_line)
                existing_lines[(receipt.id, product_id)] = new_line
            lines_count += 1
    await session.flush()
    return len(receipts), lines_count


async def _sync_account_data(
    session: AsyncSession,
    context: BootstrapContext,
    account: MarketplaceAccount,
    adapter: MarketplaceAdapter,
    run_id: UUID,
) -> dict[str, int]:
    fetched_products = adapter.fetch_products()
    fetched_listings = adapter.fetch_listings()
    orders = adapter.fetch_orders()
    returns = adapter.fetch_returns()
    finance_operations = adapter.fetch_finance_operations()
    stock_snapshots = adapter.fetch_stock_snapshots()
    purchase_receipts = adapter.fetch_purchase_receipts()

    raw_specs: list[tuple[str, str, dict[str, Any]]] = []
    for product in fetched_products:
        raw_specs.append(("product", product["internal_sku"], product))
    for listing in fetched_listings:
        raw_specs.append(("listing", listing["external_sku"], listing))
    for order in orders:
        raw_specs.append(("order", order["external_order_id"], order))
        for item in order["items"]:
            item_external_id = f"{order['external_order_id']}:{item['listing_external_sku']}"
            item_payload = {"external_order_id": order["external_order_id"], **item}
            raw_specs.append(("order_item", item_external_id, item_payload))
    for ret in returns:
        raw_specs.append(("return", ret["external_return_id"], ret))
    for op in finance_operations:
        raw_specs.append(("finance_operation", op["external_id"], op))
    for snapshot in stock_snapshots:
        snapshot_external_id = (
            f"{snapshot['warehouse_key']}:"
            f"{snapshot['listing_external_sku']}:"
            f"{snapshot['snapshot_date']}"
        )
        raw_specs.append(("stock_snapshot", snapshot_external_id, snapshot))
    for receipt in purchase_receipts:
        raw_specs.append(("purchase_receipt", receipt["document_no"], receipt))

    raw_ids = await _store_raw_events(session, account.id, run_id, raw_specs)

    product_ids = await _upsert_products(session, context.organization_id, fetched_products)
    listing_ids = await _upsert_listings(
        session, account.id, fetched_listings, product_ids
    )
    order_ids = await _upsert_orders(session, account.id, orders)
    item_ids, order_items_count = await _upsert_order_items(
        session, orders, order_ids, listing_ids, raw_ids
    )
    await _upsert_returns(
        session, account.id, returns, listing_ids, item_ids, raw_ids
    )
    await _upsert_finance_operations(
        session, account.id, finance_operations, order_ids, listing_ids, raw_ids
    )
    snapshots_count = await _upsert_stock_snapshots(
        session, stock_snapshots, context.warehouse_ids, listing_ids
    )
    receipts_count, receipt_lines_count = await _upsert_purchase_receipts(
        session,
        context.organization_id,
        purchase_receipts,
        context.supplier_ids,
        product_ids,
    )

    return {
        "raw_events": len(raw_specs),
        "products": len(product_ids),
        "listings": len(listing_ids),
        "orders": len(order_ids),
        "order_items": order_items_count,
        "returns": len(returns),
        "finance_operations": len(finance_operations),
        "purchase_receipts": receipts_count,
        "purchase_receipt_lines": receipt_lines_count,
        "stock_snapshots": snapshots_count,
    }


# ------------------------------------------------------------------ entrypoint
async def sync_marketplaces(
    session: AsyncSession,
    marketplace: str | None = None,
    as_of: date | None = None,
    *,
    commit: bool = True,
) -> list[SyncRunResult]:
    """Bootstrap catalog if needed and sync selected active account(s).

    Returns one result per account sync run; per-account failures are captured in
    the SyncRun row (status="failed") and do not abort other accounts.
    """
    if marketplace is not None and marketplace not in ("ozon", "wb"):
        raise ValueError(f"Unsupported marketplace: {marketplace}")
    anchor = as_of or moscow_today()
    context = await bootstrap_catalog(session)
    await session.flush()

    accounts: list[MarketplaceAccount]
    if marketplace is not None:
        account = context.accounts.get(marketplace)
        accounts = [account] if account is not None else []
    else:
        accounts = [
            account
            for account in context.accounts.values()
            if account.is_active
        ]

    results: list[SyncRunResult] = []
    for account in accounts:
        run_id = uuid4()
        account_id = account.id
        started_at = datetime.now(timezone.utc)
        await session.execute(
            pg_insert(SyncRun).values(
                id=run_id,
                account_id=account_id,
                started_at=started_at,
                status="running",
                stats={},
            )
        )
        adapter = build_mock_adapter(account.marketplace, anchor)
        stats: dict[str, int] = {}
        status = "completed"
        error_text: str | None = None
        try:
            async with session.begin_nested():
                stats = await _sync_account_data(
                    session, context, account, adapter, run_id
                )
        except Exception as exc:  # noqa: BLE001 - recorded on SyncRun
            status = "failed"
            error_text = f"{type(exc).__name__}: {exc}"
            stats = {}
        finished_at = datetime.now(timezone.utc)
        await session.execute(
            update(SyncRun)
            .where(SyncRun.id == run_id)
            .values(
                status=status,
                stats=stats,
                error_text=error_text,
                finished_at=finished_at,
                updated_at=func.now(),
            )
        )
        results.append(
            SyncRunResult(
                sync_run_id=run_id,
                account_id=account_id,
                marketplace=account.marketplace,
                status=status,
                stats=stats,
                error_text=error_text,
            )
        )

    if commit:
        await session.commit()
    return results
