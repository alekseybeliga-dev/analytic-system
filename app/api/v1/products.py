from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.db import get_db
from app.models.entities import Product, ProductListing

router = APIRouter(tags=["catalog"])


class ProductListingOut(BaseModel):
    id: UUID
    account_id: UUID
    marketplace: str
    external_sku: str
    status: str


class ProductOut(BaseModel):
    id: UUID
    internal_sku: str
    name: str
    brand: str | None = None
    category: str | None = None
    status: str
    listings: list[ProductListingOut]


class ProductListResponse(BaseModel):
    items: list[ProductOut]
    total: int


@router.get("/products", response_model=ProductListResponse)
async def list_products(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ProductListResponse:
    total = (await db.execute(select(func.count()).select_from(Product))).scalar_one()
    stmt = (
        select(Product)
        .options(selectinload(Product.listings).selectinload(ProductListing.account))
        .order_by(Product.internal_sku, Product.id)
        .offset(offset)
        .limit(limit)
    )
    products = (await db.execute(stmt)).scalars().all()
    items = []
    for product in products:
        listings = sorted(
            product.listings,
            key=lambda listing: (
                listing.account.marketplace if listing.account else "",
                listing.external_sku,
            ),
        )
        items.append(
            ProductOut(
                id=product.id,
                internal_sku=product.internal_sku,
                name=product.name,
                brand=product.brand,
                category=product.category,
                status=product.status,
                listings=[
                    ProductListingOut(
                        id=listing.id,
                        account_id=listing.account_id,
                        marketplace=(
                            listing.account.marketplace if listing.account else ""
                        ),
                        external_sku=listing.external_sku,
                        status=listing.status,
                    )
                    for listing in listings
                ],
            )
        )
    return ProductListResponse(items=items, total=total)
