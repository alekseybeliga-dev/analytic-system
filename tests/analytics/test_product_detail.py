from datetime import date

from helpers import Seed, utc_dt

DETAIL_URL = "/api/v1/analytics/products"


async def test_product_detail_summary_breakdowns_and_daily(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    ozon = await seed.account(org, "ozon", "Ozon Demo")
    wb = await seed.account(org, "wb", "WB Demo")
    product = await seed.product(
        org, "SKU-001", "Термокружка 500 мл", "EXPIM Home", "Посуда"
    )
    l_ozon = await seed.listing(product, ozon)
    l_wb = await seed.listing(product, wb)
    supplier = await seed.supplier(org)
    wh = await seed.warehouse(org)

    await seed.receipt(org, supplier, utc_dt(2026, 12, 1), [(product, 100, 100000)])

    await seed.order(ozon, date(2026, 12, 1), [(l_ozon, 2, 20000)])
    await seed.order(wb, date(2026, 12, 2), [(l_wb, 1, 12000)])
    await seed.sales_return(
        ozon, date(2026, 12, 2), quantity=1, amount_minor=3000, listing=l_ozon
    )

    await seed.finance(ozon, date(2026, 12, 1), "commission", -3000, listing=l_ozon)
    await seed.finance(wb, date(2026, 12, 2), "logistics", -1000, listing=l_wb)
    # Category with net zero is omitted from fee_breakdown.
    await seed.finance(wb, date(2026, 12, 2), "bonus", -500, listing=l_wb)
    await seed.finance(wb, date(2026, 12, 2), "bonus", 500, listing=l_wb)
    # Excluded operations.
    await seed.finance(
        ozon, date(2026, 12, 1), "payout", -5000, listing=l_ozon, affects_pnl=False
    )
    await seed.finance(ozon, date(2026, 12, 1), "commission", -100, listing=None)

    await seed.snapshot(wh, l_ozon, date(2026, 12, 5), 10)

    response = await api_client.get(
        f"{DETAIL_URL}/{product.id}",
        params={"date_from": "2026-12-01", "date_to": "2026-12-10"},
    )
    assert response.status_code == 200
    data = response.json()

    assert data["product"] == {
        "id": str(product.id),
        "internal_sku": "SKU-001",
        "name": "Термокружка 500 мл",
        "brand": "EXPIM Home",
        "category": "Посуда",
    }
    assert data["period"] == {"date_from": "2026-12-01", "date_to": "2026-12-10"}
    assert data["currency"] == "RUB"

    assert data["summary"] == {
        "gross_revenue_minor": 32000,
        "returns_minor": 3000,
        "net_revenue_minor": 29000,
        "cogs_minor": 2000,
        "marketplace_fees_minor": 4000,
        "contribution_profit_minor": 23000,
        "margin_pct": 79.31,
        "units_sold_gross": 3,
        "units_returned": 1,
        "units_sold_net": 2,
        "return_rate_pct": 33.33,
        "stock_qty": 10,
        "turnover_days": 50.0,
    }

    assert data["by_marketplace"] == [
        {
            "marketplace": "ozon",
            "account_id": str(ozon.id),
            "account_name": "Ozon Demo",
            "gross_revenue_minor": 20000,
            "returns_minor": 3000,
            "net_revenue_minor": 17000,
            "cogs_minor": 1000,
            "marketplace_fees_minor": 3000,
            "contribution_profit_minor": 13000,
            "margin_pct": 76.47,
            "units_sold_gross": 2,
            "units_returned": 1,
            "units_sold_net": 1,
            "return_rate_pct": 50.0,
        },
        {
            "marketplace": "wb",
            "account_id": str(wb.id),
            "account_name": "WB Demo",
            "gross_revenue_minor": 12000,
            "returns_minor": 0,
            "net_revenue_minor": 12000,
            "cogs_minor": 1000,
            "marketplace_fees_minor": 1000,
            "contribution_profit_minor": 10000,
            "margin_pct": 83.33,
            "units_sold_gross": 1,
            "units_returned": 0,
            "units_sold_net": 1,
            "return_rate_pct": 0.0,
        },
    ]

    assert data["daily"] == [
        {
            "date": "2026-12-01",
            "gross_revenue_minor": 20000,
            "returns_minor": 0,
            "net_revenue_minor": 20000,
            "cogs_minor": 2000,
            "marketplace_fees_minor": 3000,
            "contribution_profit_minor": 15000,
            "units_sold_net": 2,
        },
        {
            "date": "2026-12-02",
            "gross_revenue_minor": 12000,
            "returns_minor": 3000,
            "net_revenue_minor": 9000,
            "cogs_minor": 0,
            "marketplace_fees_minor": 1000,
            "contribution_profit_minor": 8000,
            "units_sold_net": 0,
        },
    ]

    assert data["fee_breakdown"] == [
        {"category": "commission", "amount_minor": 3000},
        {"category": "logistics", "amount_minor": 1000},
    ]
    assert sum(item["amount_minor"] for item in data["fee_breakdown"]) == data[
        "summary"
    ]["marketplace_fees_minor"]

    # Optional scope filters apply consistently to detail as well.
    wb_only = await api_client.get(
        f"{DETAIL_URL}/{product.id}",
        params={
            "date_from": "2026-12-01",
            "date_to": "2026-12-10",
            "marketplace": "wb",
        },
    )
    assert wb_only.status_code == 200
    wb_data = wb_only.json()
    assert wb_data["summary"]["gross_revenue_minor"] == 12000
    assert wb_data["summary"]["marketplace_fees_minor"] == 1000
    assert wb_data["summary"]["stock_qty"] == 0
    assert wb_data["summary"]["turnover_days"] == 0.0
    assert len(wb_data["by_marketplace"]) == 1
    assert wb_data["by_marketplace"][0]["marketplace"] == "wb"
    assert [d["date"] for d in wb_data["daily"]] == ["2026-12-02"]
    assert wb_data["fee_breakdown"] == [
        {"category": "logistics", "amount_minor": 1000}
    ]


async def test_product_detail_empty_product_and_negative_margin(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    acc = await seed.account(org)
    supplier = await seed.supplier(org)

    empty_product = await seed.product(org, "SKU-EMPTY")
    response = await api_client.get(
        f"{DETAIL_URL}/{empty_product.id}",
        params={"date_from": "2026-12-01", "date_to": "2026-12-10"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["summary"] == {
        "gross_revenue_minor": 0,
        "returns_minor": 0,
        "net_revenue_minor": 0,
        "cogs_minor": 0,
        "marketplace_fees_minor": 0,
        "contribution_profit_minor": 0,
        "margin_pct": 0.0,
        "units_sold_gross": 0,
        "units_returned": 0,
        "units_sold_net": 0,
        "return_rate_pct": 0.0,
        "stock_qty": 0,
        "turnover_days": None,
    }
    assert data["by_marketplace"] == []
    assert data["daily"] == []
    assert data["fee_breakdown"] == []

    negative = await seed.product(org, "SKU-NEG")
    listing = await seed.listing(negative, acc)
    await seed.receipt(org, supplier, utc_dt(2026, 12, 1), [(negative, 1, 15000)])
    await seed.order(acc, date(2026, 12, 2), [(listing, 1, 10000)])
    await seed.finance(acc, date(2026, 12, 2), "commission", -2000, listing=listing)

    neg_response = await api_client.get(
        f"{DETAIL_URL}/{negative.id}",
        params={"date_from": "2026-12-01", "date_to": "2026-12-10"},
    )
    assert neg_response.status_code == 200
    neg_data = neg_response.json()
    assert neg_data["summary"]["cogs_minor"] == 15000
    assert neg_data["summary"]["contribution_profit_minor"] == -7000
    assert neg_data["summary"]["margin_pct"] == -70.0
    assert neg_data["by_marketplace"][0]["margin_pct"] == -70.0
    assert neg_data["daily"][0]["contribution_profit_minor"] == -7000
    assert neg_data["fee_breakdown"] == [
        {"category": "commission", "amount_minor": 2000}
    ]
