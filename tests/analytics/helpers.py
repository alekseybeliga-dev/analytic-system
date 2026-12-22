from __future__ import annotations

from datetime import date, datetime, time, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    FinanceOperation,
    MarketplaceAccount,
    Organization,
    Product,
    ProductListing,
    PurchaseReceipt,
    PurchaseReceiptLine,
    SalesOrder,
    SalesOrderItem,
    SalesReturn,
    StockSnapshot,
    Supplier,
    Warehouse,
)


class Seed:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._counters: dict[str, int] = {}

    def _next(self, key: str) -> int:
        value = self._counters.get(key, 0) + 1
        self._counters[key] = value
        return value

    async def _add(self, obj):
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def organization(self, name: str = "Test Org") -> Organization:
        return await self._add(Organization(id=uuid4(), name=name))

    async def account(
        self,
        organization: Organization,
        marketplace: str = "ozon",
        name: str | None = None,
    ) -> MarketplaceAccount:
        n = self._next("account")
        return await self._add(
            MarketplaceAccount(
                id=uuid4(),
                organization_id=organization.id,
                marketplace=marketplace,
                name=name or f"{marketplace.upper()} Demo {n}",
                external_account_id=f"ACC-{n}",
                currency="RUB",
                timezone="Europe/Moscow",
                is_active=True,
            )
        )

    async def product(
        self,
        organization: Organization,
        internal_sku: str,
        name: str | None = None,
        brand: str | None = "EXPIM Home",
        category: str | None = "Посуда",
    ) -> Product:
        return await self._add(
            Product(
                id=uuid4(),
                organization_id=organization.id,
                internal_sku=internal_sku,
                name=name or f"Product {internal_sku}",
                brand=brand,
                category=category,
                status="active",
            )
        )

    async def listing(
        self,
        product: Product,
        account: MarketplaceAccount,
        external_sku: str | None = None,
    ) -> ProductListing:
        n = self._next("listing")
        return await self._add(
            ProductListing(
                id=uuid4(),
                product_id=product.id,
                account_id=account.id,
                external_sku=external_sku or f"EXT-{n}",
                status="active",
            )
        )

    async def supplier(
        self, organization: Organization, name: str = "Supplier"
    ) -> Supplier:
        return await self._add(
            Supplier(
                id=uuid4(),
                organization_id=organization.id,
                name=name,
                currency="RUB",
            )
        )

    async def receipt(
        self,
        organization: Organization,
        supplier: Supplier,
        received_at: datetime,
        lines: list[tuple[Product, int, int]],
    ) -> PurchaseReceipt:
        receipt_id = uuid4()
        receipt = await self._add(
            PurchaseReceipt(
                id=receipt_id,
                organization_id=organization.id,
                supplier_id=supplier.id,
                received_at=received_at,
                currency="RUB",
                exchange_rate=Decimal("1"),
                status="posted",
            )
        )
        for product, quantity, amount_base_minor in lines:
            unit_cost = (
                amount_base_minor // quantity if quantity else amount_base_minor
            )
            await self._add(
                PurchaseReceiptLine(
                    id=uuid4(),
                    receipt_id=receipt_id,
                    product_id=product.id,
                    quantity=quantity,
                    unit_cost_minor=unit_cost,
                    currency="RUB",
                    amount_base_minor=amount_base_minor,
                )
            )
        return receipt

    async def order(
        self,
        account: MarketplaceAccount,
        business_date: date,
        items: list[tuple[ProductListing, int, int]],
        *,
        status: str = "delivered",
        external_order_id: str | None = None,
    ) -> tuple[SalesOrder, list[SalesOrderItem]]:
        n = self._next("order")
        order_id = uuid4()
        order = await self._add(
            SalesOrder(
                id=order_id,
                account_id=account.id,
                external_order_id=external_order_id or f"ORD-{n}",
                ordered_at=datetime.combine(
                    business_date, time(10, 0), tzinfo=timezone.utc
                ),
                business_date=business_date,
                status=status,
                currency="RUB",
                total_amount_minor=sum(gross for _, _, gross in items),
            )
        )
        order_items: list[SalesOrderItem] = []
        for listing, quantity, gross_amount_minor in items:
            unit_price = (
                gross_amount_minor // quantity if quantity else gross_amount_minor
            )
            item = await self._add(
                SalesOrderItem(
                    id=uuid4(),
                    order_id=order_id,
                    listing_id=listing.id,
                    quantity=quantity,
                    unit_price_minor=unit_price,
                    discount_minor=0,
                    gross_amount_minor=gross_amount_minor,
                    currency="RUB",
                )
            )
            order_items.append(item)
        return order, order_items

    async def sales_return(
        self,
        account: MarketplaceAccount,
        business_date: date,
        *,
        quantity: int = 1,
        amount_minor: int = 0,
        listing: ProductListing | None = None,
        order_item: SalesOrderItem | None = None,
        external_return_id: str | None = None,
        reason: str | None = None,
    ) -> SalesReturn:
        n = self._next("return")
        return await self._add(
            SalesReturn(
                id=uuid4(),
                account_id=account.id,
                order_item_id=order_item.id if order_item is not None else None,
                listing_id=listing.id if listing is not None else None,
                external_return_id=external_return_id or f"RET-{n}",
                returned_at=datetime.combine(
                    business_date, time(12, 0), tzinfo=timezone.utc
                ),
                business_date=business_date,
                quantity=quantity,
                amount_minor=amount_minor,
                reason=reason,
            )
        )

    async def finance(
        self,
        account: MarketplaceAccount,
        business_date: date,
        category: str,
        amount_minor: int,
        *,
        listing: ProductListing | None = None,
        affects_pnl: bool = True,
        external_id: str | None = None,
    ) -> FinanceOperation:
        n = self._next("finance")
        return await self._add(
            FinanceOperation(
                id=uuid4(),
                account_id=account.id,
                listing_id=listing.id if listing is not None else None,
                external_id=external_id or f"FIN-{n}",
                category=category,
                occurred_at=datetime.combine(
                    business_date, time(12, 0), tzinfo=timezone.utc
                ),
                business_date=business_date,
                amount_minor=amount_minor,
                currency="RUB",
                affects_pnl=affects_pnl,
            )
        )

    async def warehouse(
        self, organization: Organization, name: str = "Main WH", type_: str = "own"
    ) -> Warehouse:
        return await self._add(
            Warehouse(
                id=uuid4(),
                organization_id=organization.id,
                name=name,
                type=type_,
            )
        )

    async def snapshot(
        self,
        warehouse: Warehouse,
        listing: ProductListing,
        snapshot_date: date,
        quantity: int,
    ) -> StockSnapshot:
        return await self._add(
            StockSnapshot(
                id=uuid4(),
                warehouse_id=warehouse.id,
                listing_id=listing.id,
                snapshot_date=snapshot_date,
                quantity=quantity,
                reserved_qty=0,
                in_transit_qty=0,
            )
        )


def utc_dt(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


__all__ = ["Seed", "utc_dt"]
