from __future__ import annotations

from sqlalchemy import func, select

from app.models.entities import (
    FinanceOperation,
    MarketplaceAccount,
    Product,
    ProductListing,
    RawMarketplaceEvent,
    SalesOrder,
    SalesReturn,
    StockSnapshot,
    SyncRun,
)

AS_OF = "2026-12-22"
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


async def _count(session, model) -> int:
    return (await session.execute(select(func.count()).select_from(model))).scalar_one()


async def test_api_sync_wb_and_sync_runs_and_products(api_client, db_session):
    response = await api_client.post(
        "/api/v1/integrations/sync",
        json={"marketplace": "wb", "as_of": AS_OF},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["as_of"] == AS_OF
    assert len(body["runs"]) == 1
    run = body["runs"][0]
    assert run["marketplace"] == "wb"
    assert run["status"] == "completed"
    assert STAT_KEYS <= set(run["stats"])
    assert all(run["stats"][key] > 0 for key in STAT_KEYS)
    assert run["sync_run_id"] and run["account_id"]

    # Catalog bootstrapped, only wb domain data synced.
    assert await _count(db_session, Product) == 12
    assert await _count(db_session, ProductListing) == 16
    accounts = (await db_session.execute(select(MarketplaceAccount))).scalars().all()
    wb_account = next(a for a in accounts if a.marketplace == "wb")
    assert await _count(db_session, SalesOrder) > 0
    assert (
        await db_session.execute(
            select(func.count())
            .select_from(SalesOrder)
            .where(SalesOrder.account_id != wb_account.id)
        )
    ).scalar_one() == 0

    runs_response = await api_client.get("/api/v1/sync-runs?limit=5&offset=0")
    assert runs_response.status_code == 200
    runs_body = runs_response.json()
    assert runs_body["total"] == 1
    item = runs_body["items"][0]
    assert item["id"] == run["sync_run_id"]
    assert item["account_id"] == run["account_id"]
    assert item["account_name"] == "Wildberries Demo"
    assert item["marketplace"] == "wb"
    assert item["status"] == "completed"
    assert item["started_at"] and item["finished_at"]
    assert item["error_text"] is None
    assert STAT_KEYS <= set(item["stats"])

    products_response = await api_client.get("/api/v1/products?limit=5&offset=0")
    assert products_response.status_code == 200
    products_body = products_response.json()
    assert products_body["total"] == 12
    assert [p["internal_sku"] for p in products_body["items"]] == [
        "SKU-001",
        "SKU-002",
        "SKU-003",
        "SKU-004",
        "SKU-005",
    ]
    first = products_body["items"][0]
    assert set(first) >= {"id", "internal_sku", "name", "brand", "category", "status", "listings"}
    assert {l["marketplace"] for l in first["listings"]} == {"ozon", "wb"}
    for listing in first["listings"]:
        assert set(listing) == {
            "id",
            "account_id",
            "marketplace",
            "external_sku",
            "status",
        }

    page2 = await api_client.get("/api/v1/products?limit=5&offset=10")
    assert page2.status_code == 200
    body2 = page2.json()
    assert body2["total"] == 12
    assert [p["internal_sku"] for p in body2["items"]] == ["SKU-011", "SKU-012"]

    # Validation and 4xx boundaries.
    bad_limit = await api_client.get("/api/v1/products?limit=0")
    assert bad_limit.status_code == 422
    bad_sync = await api_client.post(
        "/api/v1/integrations/sync",
        json={"marketplace": "yandex"},
    )
    assert bad_sync.status_code == 422
    bad_runs = await api_client.get("/api/v1/sync-runs?limit=101")
    assert bad_runs.status_code == 422
    await db_session.close()


async def test_api_sync_all_idempotent_and_runs_order(api_client, db_session):
    first = await api_client.post(
        "/api/v1/integrations/sync",
        json={"as_of": AS_OF},
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["status"] == "completed"
    assert {r["marketplace"] for r in first_body["runs"]} == {"ozon", "wb"}
    assert len(first_body["runs"]) == 2

    models = [
        Product,
        ProductListing,
        SalesOrder,
        SalesReturn,
        FinanceOperation,
        StockSnapshot,
        RawMarketplaceEvent,
    ]
    counts_before = {model.__tablename__: await _count(db_session, model) for model in models}
    assert all(value > 0 for value in counts_before.values())

    second = await api_client.post(
        "/api/v1/integrations/sync",
        json={"as_of": AS_OF},
    )
    assert second.status_code == 200
    assert {r["status"] for r in second.json()["runs"]} == {"completed"}
    counts_after = {model.__tablename__: await _count(db_session, model) for model in models}
    assert counts_after == counts_before
    assert await _count(db_session, SyncRun) == 4

    runs_response = await api_client.get("/api/v1/sync-runs")
    assert runs_response.status_code == 200
    runs_body = runs_response.json()
    assert runs_body["total"] == 4
    assert len(runs_body["items"]) == 4
    started = [item["started_at"] for item in runs_body["items"]]
    assert started == sorted(started, reverse=True)

    limited = await api_client.get("/api/v1/sync-runs?limit=2&offset=1")
    assert limited.status_code == 200
    limited_body = limited.json()
    assert limited_body["total"] == 4
    assert len(limited_body["items"]) == 2
    assert [i["id"] for i in limited_body["items"]] == [
        i["id"] for i in runs_body["items"][1:3]
    ]
    await db_session.close()


async def test_api_sync_accepts_empty_body(api_client, db_session):
    response = await api_client.post("/api/v1/integrations/sync")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert len(body["runs"]) == 2
    assert all(run["status"] == "completed" for run in body["runs"])
    await db_session.close()


async def test_api_sync_partial_and_total_failure(api_client, db_session, monkeypatch):
    from app.modules.marketplaces import service as service_module

    original = service_module._sync_account_data

    async def fail_ozon(session, context, account, adapter, run_id):
        if account.marketplace == "ozon":
            raise RuntimeError("boom ozon")
        return await original(session, context, account, adapter, run_id)

    monkeypatch.setattr(service_module, "_sync_account_data", fail_ozon)

    # Partial failure: HTTP 200 with failed run details.
    response = await api_client.post(
        "/api/v1/integrations/sync",
        json={"as_of": AS_OF},
    )
    assert response.status_code == 200
    runs = {run["marketplace"]: run for run in response.json()["runs"]}
    assert runs["ozon"]["status"] == "failed"
    assert "boom ozon" in runs["ozon"]["error_text"]
    assert runs["wb"]["status"] == "completed"
    assert await _count(db_session, SyncRun) == 2

    runs_list = (await api_client.get("/api/v1/sync-runs")).json()
    assert runs_list["total"] == 2
    failed_items = [item for item in runs_list["items"] if item["status"] == "failed"]
    assert len(failed_items) == 1
    assert failed_items[0]["marketplace"] == "ozon"
    assert failed_items[0]["error_text"]

    # Total failure: HTTP 500 with {"detail": ...}.
    failed_response = await api_client.post(
        "/api/v1/integrations/sync",
        json={"marketplace": "ozon", "as_of": AS_OF},
    )
    assert failed_response.status_code == 500
    assert "boom ozon" in failed_response.json()["detail"]
    assert await _count(db_session, SyncRun) == 3
    await db_session.close()
