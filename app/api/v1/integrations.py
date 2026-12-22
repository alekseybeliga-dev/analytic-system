from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.integrations.timeutils import moscow_today
from app.models.entities import MarketplaceAccount, SyncRun
from app.modules.marketplaces.service import sync_marketplaces

router = APIRouter(tags=["integrations"])


class SyncRequest(BaseModel):
    marketplace: Literal["ozon", "wb"] | None = None
    as_of: date | None = None


class SyncRunOut(BaseModel):
    sync_run_id: UUID
    account_id: UUID
    marketplace: str
    status: str
    stats: dict[str, Any] = Field(default_factory=dict)
    error_text: str | None = None


class SyncResponse(BaseModel):
    status: str
    as_of: date
    runs: list[SyncRunOut]


class SyncRunItem(BaseModel):
    id: UUID
    account_id: UUID
    account_name: str
    marketplace: str
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    error_text: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)


class SyncRunListResponse(BaseModel):
    items: list[SyncRunItem]
    total: int


@router.post("/integrations/sync", response_model=SyncResponse)
async def sync_integrations(
    payload: SyncRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> SyncResponse:
    request = payload or SyncRequest()
    anchor = request.as_of or moscow_today()
    try:
        results = await sync_marketplaces(
            db,
            marketplace=request.marketplace,
            as_of=anchor,
            commit=True,
        )
    except Exception as exc:  # noqa: BLE001 - mapped to contract error shape
        await db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    runs = [
        SyncRunOut(
            sync_run_id=result.sync_run_id,
            account_id=result.account_id,
            marketplace=result.marketplace,
            status=result.status,
            stats=result.stats,
            error_text=result.error_text,
        )
        for result in results
    ]
    if not runs or not any(run.status == "completed" for run in runs):
        detail = next((run.error_text for run in runs if run.error_text), None)
        raise HTTPException(status_code=500, detail=detail or "Marketplace sync failed")
    return SyncResponse(status="completed", as_of=anchor, runs=runs)


@router.get("/sync-runs", response_model=SyncRunListResponse)
async def list_sync_runs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> SyncRunListResponse:
    total = (await db.execute(select(func.count()).select_from(SyncRun))).scalar_one()
    stmt = (
        select(SyncRun, MarketplaceAccount.name, MarketplaceAccount.marketplace)
        .join(MarketplaceAccount, SyncRun.account_id == MarketplaceAccount.id)
        .order_by(SyncRun.started_at.desc(), SyncRun.id.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    items = [
        SyncRunItem(
            id=run.id,
            account_id=run.account_id,
            account_name=account_name,
            marketplace=marketplace,
            status=run.status,
            started_at=run.started_at,
            finished_at=run.finished_at,
            error_text=run.error_text,
            stats=run.stats or {},
        )
        for run, account_name, marketplace in rows
    ]
    return SyncRunListResponse(items=items, total=total)
