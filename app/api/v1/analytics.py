from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.analytics.service import (
    InvalidDateRangeError,
    ProductNotFoundError,
    get_product_analytics,
    get_products_analytics,
)
from app.schemas.analytics import ProductDetailResponse, ProductListResponse

router = APIRouter(tags=["analytics"])

SortField = Literal[
    "contribution_profit_minor",
    "net_revenue_minor",
    "margin_pct",
    "return_rate_pct",
    "units_sold_net",
    "turnover_days",
    "internal_sku",
]


@router.get("/analytics/products", response_model=ProductListResponse)
async def list_product_analytics(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    account_id: UUID | None = Query(default=None),
    marketplace: Literal["ozon", "wb"] | None = Query(default=None),
    sort: SortField = Query(default="contribution_profit_minor"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> ProductListResponse:
    try:
        return await get_products_analytics(
            session,
            date_from=date_from,
            date_to=date_to,
            account_id=account_id,
            marketplace=marketplace,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
        )
    except InvalidDateRangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/analytics/products/{product_id}", response_model=ProductDetailResponse
)
async def get_product_analytics_detail(
    product_id: UUID,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    account_id: UUID | None = Query(default=None),
    marketplace: Literal["ozon", "wb"] | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> ProductDetailResponse:
    try:
        return await get_product_analytics(
            session,
            product_id,
            date_from=date_from,
            date_to=date_to,
            account_id=account_id,
            marketplace=marketplace,
        )
    except InvalidDateRangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProductNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Product not found") from exc
