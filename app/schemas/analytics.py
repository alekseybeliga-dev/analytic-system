from __future__ import annotations

from datetime import date as date_type
from uuid import UUID

from pydantic import BaseModel


class PeriodSchema(BaseModel):
    date_from: date_type
    date_to: date_type


class ProductMetricsSchema(BaseModel):
    gross_revenue_minor: int
    returns_minor: int
    net_revenue_minor: int
    cogs_minor: int
    marketplace_fees_minor: int
    contribution_profit_minor: int
    margin_pct: float
    units_sold_gross: int
    units_returned: int
    units_sold_net: int
    return_rate_pct: float
    stock_qty: int
    turnover_days: float | None


class ProductListItemSchema(ProductMetricsSchema):
    product_id: UUID
    internal_sku: str
    product_name: str
    brand: str | None
    category: str | None
    marketplaces: list[str]


class ProductListResponse(BaseModel):
    period: PeriodSchema
    currency: str = "RUB"
    items: list[ProductListItemSchema]
    total: int


class ProductInfoSchema(BaseModel):
    id: UUID
    internal_sku: str
    name: str
    brand: str | None
    category: str | None


class MarketplaceMetricsSchema(BaseModel):
    gross_revenue_minor: int
    returns_minor: int
    net_revenue_minor: int
    cogs_minor: int
    marketplace_fees_minor: int
    contribution_profit_minor: int
    margin_pct: float
    units_sold_gross: int
    units_returned: int
    units_sold_net: int
    return_rate_pct: float


class MarketplaceBreakdownItemSchema(MarketplaceMetricsSchema):
    marketplace: str
    account_id: UUID
    account_name: str


class DailyItemSchema(BaseModel):
    date: date_type
    gross_revenue_minor: int
    returns_minor: int
    net_revenue_minor: int
    cogs_minor: int
    marketplace_fees_minor: int
    contribution_profit_minor: int
    units_sold_net: int


class FeeBreakdownItemSchema(BaseModel):
    category: str
    amount_minor: int


class ProductDetailResponse(BaseModel):
    product: ProductInfoSchema
    period: PeriodSchema
    currency: str = "RUB"
    summary: ProductMetricsSchema
    by_marketplace: list[MarketplaceBreakdownItemSchema]
    daily: list[DailyItemSchema]
    fee_breakdown: list[FeeBreakdownItemSchema]
