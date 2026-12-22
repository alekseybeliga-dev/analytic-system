from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    accounts: Mapped[list[MarketplaceAccount]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    products: Mapped[list[Product]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )


class MarketplaceAccount(Base, TimestampMixin):
    __tablename__ = "marketplace_accounts"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "marketplace",
            "external_account_id",
            name="uq_marketplace_accounts_org_marketplace_external",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    marketplace: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    external_account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/Moscow")
    credentials_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organization: Mapped[Organization] = relationship(back_populates="accounts")
    listings: Mapped[list[ProductListing]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    orders: Mapped[list[SalesOrder]] = relationship(back_populates="account")
    sync_runs: Mapped[list[SyncRun]] = relationship(back_populates="account")


class Product(Base, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "internal_sku", name="uq_products_org_sku"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    internal_sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(128), nullable=True)
    category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    organization: Mapped[Organization] = relationship(back_populates="products")
    listings: Mapped[list[ProductListing]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    purchase_lines: Mapped[list[PurchaseReceiptLine]] = relationship(back_populates="product")


class ProductListing(Base, TimestampMixin):
    __tablename__ = "product_listings"
    __table_args__ = (
        UniqueConstraint("account_id", "external_sku", name="uq_product_listings_account_sku"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("marketplace_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_sku: Mapped[str] = mapped_column(String(128), nullable=False)
    external_product_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    product: Mapped[Product] = relationship(back_populates="listings")
    account: Mapped[MarketplaceAccount] = relationship(back_populates="listings")


class RawMarketplaceEvent(Base, TimestampMixin):
    __tablename__ = "raw_marketplace_events"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "entity_type",
            "external_id",
            "checksum",
            name="uq_raw_events_account_entity_external_checksum",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("marketplace_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sync_run_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("sync_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SyncRun(Base, TimestampMixin):
    __tablename__ = "sync_runs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("marketplace_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")
    error_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    account: Mapped[MarketplaceAccount] = relationship(back_populates="sync_runs")


class SalesOrder(Base, TimestampMixin):
    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint("account_id", "external_order_id", name="uq_sales_orders_account_external"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("marketplace_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_order_id: Mapped[str] = mapped_column(String(128), nullable=False)
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="delivered")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    total_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    account: Mapped[MarketplaceAccount] = relationship(back_populates="orders")
    items: Mapped[list[SalesOrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    finance_operations: Mapped[list[FinanceOperation]] = relationship(back_populates="related_order")


class SalesOrderItem(Base, TimestampMixin):
    __tablename__ = "sales_order_items"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("sales_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("product_listings.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    gross_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    raw_event_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("raw_marketplace_events.id", ondelete="SET NULL"), nullable=True
    )

    order: Mapped[SalesOrder] = relationship(back_populates="items")
    listing: Mapped[ProductListing] = relationship()
    returns: Mapped[list[SalesReturn]] = relationship(
        back_populates="order_item", cascade="all, delete-orphan"
    )


class SalesReturn(Base, TimestampMixin):
    __tablename__ = "sales_returns"
    __table_args__ = (
        UniqueConstraint("account_id", "external_return_id", name="uq_sales_returns_account_external"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("marketplace_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_item_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("sales_order_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("product_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    external_return_id: Mapped[str] = mapped_column(String(128), nullable=False)
    returned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_event_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("raw_marketplace_events.id", ondelete="SET NULL"), nullable=True
    )

    order_item: Mapped[SalesOrderItem | None] = relationship(back_populates="returns")
    listing: Mapped[ProductListing | None] = relationship()


class FinanceOperation(Base, TimestampMixin):
    __tablename__ = "finance_operations"
    __table_args__ = (
        UniqueConstraint(
            "account_id", "external_id", name="uq_finance_operations_account_external"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("marketplace_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    related_order_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("sales_orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("product_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    affects_pnl: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    raw_event_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("raw_marketplace_events.id", ondelete="SET NULL"), nullable=True
    )

    account: Mapped[MarketplaceAccount] = relationship()
    related_order: Mapped[SalesOrder | None] = relationship(back_populates="finance_operations")
    listing: Mapped[ProductListing | None] = relationship()


class Supplier(Base, TimestampMixin):
    __tablename__ = "suppliers"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")


class PurchaseReceipt(Base, TimestampMixin):
    __tablename__ = "purchase_receipts"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_no: Mapped[str | None] = mapped_column(String(128), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("1"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="posted")

    supplier: Mapped[Supplier] = relationship()
    lines: Mapped[list[PurchaseReceiptLine]] = relationship(
        back_populates="receipt", cascade="all, delete-orphan"
    )


class PurchaseReceiptLine(Base, TimestampMixin):
    __tablename__ = "purchase_receipt_lines"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    receipt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("purchase_receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    amount_base_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)

    receipt: Mapped[PurchaseReceipt] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship(back_populates="purchase_lines")


class Warehouse(Base, TimestampMixin):
    __tablename__ = "warehouses"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False, default="own")

    snapshots: Mapped[list[StockSnapshot]] = relationship(
        back_populates="warehouse", cascade="all, delete-orphan"
    )


class StockSnapshot(Base, TimestampMixin):
    __tablename__ = "stock_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "warehouse_id", "listing_id", "snapshot_date", name="uq_stock_snapshots_wh_listing_date"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    warehouse_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("product_listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    in_transit_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    warehouse: Mapped[Warehouse] = relationship(back_populates="snapshots")
    listing: Mapped[ProductListing] = relationship()
