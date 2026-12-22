"""Cross-module integration test: sync mocks -> analytics API -> product detail."""

from __future__ import annotations

from datetime import date


async def test_full_flow(api_client):
    as_of = "2026-12-22"
    date_from = "2026-11-23"
    date_to = "2026-12-22"

    sync_response = await api_client.post("/api/v1/integrations/sync", json={"as_of": as_of})
    assert sync_response.status_code == 200, sync_response.text
    sync_body = sync_response.json()
    assert sync_body["status"] == "completed"
    assert {run["marketplace"] for run in sync_body["runs"]} == {"ozon", "wb"}
    assert all(run["status"] == "completed" for run in sync_body["runs"])

    products_response = await api_client.get("/api/v1/products")
    assert products_response.status_code == 200, products_response.text
    products_body = products_response.json()
    assert products_body["total"] == 12
    assert len(products_body["items"]) == 12

    analytics_response = await api_client.get(
        "/api/v1/analytics/products",
        params={"date_from": date_from, "date_to": date_to},
    )
    assert analytics_response.status_code == 200, analytics_response.text
    analytics = analytics_response.json()
    assert analytics["period"] == {"date_from": date_from, "date_to": date_to}
    assert analytics["currency"] == "RUB"
    assert analytics["items"], "analytics should contain synced products"
    assert analytics["total"] == len(analytics["items"])

    for item in analytics["items"]:
        assert item["net_revenue_minor"] == item["gross_revenue_minor"] - item["returns_minor"]
        assert (
            item["contribution_profit_minor"]
            == item["net_revenue_minor"]
            - item["cogs_minor"]
            - item["marketplace_fees_minor"]
        )
        assert item["units_sold_net"] == item["units_sold_gross"] - item["units_returned"]
        assert isinstance(item["marketplaces"], list)

    first = analytics["items"][0]
    detail_response = await api_client.get(
        f"/api/v1/analytics/products/{first['product_id']}",
        params={"date_from": date_from, "date_to": date_to},
    )
    assert detail_response.status_code == 200, detail_response.text
    detail = detail_response.json()
    assert detail["product"]["id"] == first["product_id"]
    assert detail["summary"]["net_revenue_minor"] == first["net_revenue_minor"]
    assert detail["summary"]["contribution_profit_minor"] == first["contribution_profit_minor"]
    assert detail["daily"], "detail should contain daily series for top product"
    assert detail["by_marketplace"], "detail should contain marketplace breakdown"
    assert detail["fee_breakdown"], "detail should contain fee breakdown"
    assert sum(row["amount_minor"] for row in detail["fee_breakdown"]) == detail["summary"][
        "marketplace_fees_minor"
    ]

    # Idempotency: a repeated sync with the same as_of must not create new products.
    repeat_sync = await api_client.post("/api/v1/integrations/sync", json={"as_of": as_of})
    assert repeat_sync.status_code == 200, repeat_sync.text
    repeat_analytics = await api_client.get(
        "/api/v1/analytics/products",
        params={"date_from": date_from, "date_to": date_to},
    )
    assert repeat_analytics.status_code == 200
    assert repeat_analytics.json()["total"] == analytics["total"]

    sync_runs = await api_client.get("/api/v1/sync-runs", params={"limit": 10})
    assert sync_runs.status_code == 200
    runs = sync_runs.json()
    assert runs["total"] >= 4
    assert all({"id", "marketplace", "status", "started_at"} <= set(run) for run in runs["items"])

    # Invalid period returns 400.
    bad_range = await api_client.get(
        "/api/v1/analytics/products",
        params={"date_from": date_to, "date_to": date(2026, 12, 1).isoformat()},
    )
    assert bad_range.status_code == 400

    missing = await api_client.get(
        "/api/v1/analytics/products/00000000-0000-0000-0000-000000000000",
        params={"date_from": date_from, "date_to": date_to},
    )
    assert missing.status_code == 404
