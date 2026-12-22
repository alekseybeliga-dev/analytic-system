from datetime import date

from helpers import Seed, utc_dt

LIST_URL = "/api/v1/analytics/products"


async def test_metrics_calculation_and_exclusions(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    acc = await seed.account(org, "ozon", "Ozon Demo")
    product = await seed.product(org, "SKU-001", "Термокружка 500 мл", "EXPIM Home", "Посуда")
    listing = await seed.listing(product, acc)
    supplier = await seed.supplier(org)

    await seed.receipt(org, supplier, utc_dt(2026, 12, 1, 10), [(product, 10, 40000)])

    await seed.order(acc, date(2026, 12, 1), [(listing, 6, 60000)])
    # Cancelled orders are ignored.
    await seed.order(acc, date(2026, 12, 2), [(listing, 5, 50000)], status="cancelled")

    await seed.sales_return(
        acc, date(2026, 12, 3), quantity=1, amount_minor=3000, listing=listing
    )

    await seed.finance(acc, date(2026, 12, 1), "commission", -8000, listing=listing)
    await seed.finance(acc, date(2026, 12, 2), "logistics", -5000, listing=listing)
    await seed.finance(acc, date(2026, 12, 2), "advertising", -2000, listing=listing)
    await seed.finance(acc, date(2026, 12, 3), "compensation", 1000, listing=listing)
    # Excluded: payout, affects_pnl=false, null listing_id.
    await seed.finance(
        acc, date(2026, 12, 1), "payout", -10000, listing=listing, affects_pnl=False
    )
    await seed.finance(
        acc, date(2026, 12, 1), "commission", -999, listing=listing, affects_pnl=False
    )
    await seed.finance(acc, date(2026, 12, 1), "commission", -777, listing=None)

    wh1 = await seed.warehouse(org, "WH1")
    wh2 = await seed.warehouse(org, "WH2")
    await seed.snapshot(wh1, listing, date(2026, 12, 1), 100)
    await seed.snapshot(wh1, listing, date(2026, 12, 5), 20)
    await seed.snapshot(wh2, listing, date(2026, 12, 10), 5)
    # Snapshot after date_to must not be considered.
    await seed.snapshot(wh2, listing, date(2026, 12, 20), 999)

    response = await api_client.get(
        LIST_URL, params={"date_from": "2026-12-01", "date_to": "2026-12-10"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["period"] == {"date_from": "2026-12-01", "date_to": "2026-12-10"}
    assert data["currency"] == "RUB"
    assert data["total"] == 1
    assert data["items"] == [
        {
            "product_id": str(product.id),
            "internal_sku": "SKU-001",
            "product_name": "Термокружка 500 мл",
            "brand": "EXPIM Home",
            "category": "Посуда",
            "marketplaces": ["ozon"],
            "gross_revenue_minor": 60000,
            "returns_minor": 3000,
            "net_revenue_minor": 57000,
            "cogs_minor": 20000,
            "marketplace_fees_minor": 14000,
            "contribution_profit_minor": 23000,
            "margin_pct": 40.35,
            "units_sold_gross": 6,
            "units_returned": 1,
            "units_sold_net": 5,
            "return_rate_pct": 16.67,
            "stock_qty": 25,
            "turnover_days": 50.0,
        }
    ]


async def test_weighted_average_cost_and_receipt_cutoff(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    acc = await seed.account(org)
    product = await seed.product(org, "SKU-COST")
    listing = await seed.listing(product, acc)
    supplier = await seed.supplier(org)

    # Two receipts in UTC before Moscow end of 2026-12-31 (2026-12-31 21:00 UTC).
    await seed.receipt(org, supplier, utc_dt(2026, 12, 1, 10), [(product, 10, 100000)])
    await seed.receipt(
        org, supplier, utc_dt(2026, 12, 31, 20, 59), [(product, 10, 300000)]
    )
    # Exactly at Moscow midnight of the next day -> excluded.
    await seed.receipt(
        org, supplier, utc_dt(2026, 12, 31, 21, 0), [(product, 100, 9000000)]
    )
    await seed.order(acc, date(2026, 12, 15), [(listing, 3, 100000)])

    response = await api_client.get(
        LIST_URL, params={"date_from": "2026-12-15", "date_to": "2026-12-31"}
    )
    assert response.status_code == 200
    item = response.json()["items"][0]
    # Average = (100000 + 300000) / 20 = 20000, COGS = 3 * 20000.
    assert item["cogs_minor"] == 60000
    assert item["contribution_profit_minor"] == 40000


async def test_cogs_rounding_negative_units_and_no_receipts(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    acc = await seed.account(org)
    supplier = await seed.supplier(org)

    p1 = await seed.product(org, "SKU-1")
    l1 = await seed.listing(p1, acc)
    await seed.receipt(org, supplier, utc_dt(2026, 12, 1), [(p1, 2, 1001)])
    await seed.order(acc, date(2026, 12, 2), [(l1, 1, 10000)])

    p2 = await seed.product(org, "SKU-2")
    l2 = await seed.listing(p2, acc)
    await seed.order(acc, date(2026, 12, 2), [(l2, 2, 20000)])

    p3 = await seed.product(org, "SKU-3")
    l3 = await seed.listing(p3, acc)
    await seed.receipt(org, supplier, utc_dt(2026, 12, 1), [(p3, 2, 1001)])
    await seed.sales_return(
        acc, date(2026, 12, 3), quantity=1, amount_minor=1000, listing=l3
    )

    response = await api_client.get(
        LIST_URL,
        params={
            "date_from": "2026-12-01",
            "date_to": "2026-12-05",
            "sort": "internal_sku",
            "order": "asc",
        },
    )
    assert response.status_code == 200
    items = {item["internal_sku"]: item for item in response.json()["items"]}
    assert items["SKU-1"]["cogs_minor"] == 501  # 1 * 500.5 -> 501
    assert items["SKU-2"]["cogs_minor"] == 0  # no receipts
    assert items["SKU-2"]["contribution_profit_minor"] == 20000
    # Negative net units produce negative COGS: -1 * 500.5 -> -501.
    assert items["SKU-3"]["units_sold_net"] == -1
    assert items["SKU-3"]["cogs_minor"] == -501
    assert items["SKU-3"]["contribution_profit_minor"] == -1000 - (-501)
    assert items["SKU-3"]["return_rate_pct"] == 0.0
    assert items["SKU-3"]["turnover_days"] is None


async def test_returns_use_own_business_date_and_listing_fallback(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    acc = await seed.account(org)
    p1 = await seed.product(org, "SKU-P1")
    l1 = await seed.listing(p1, acc)
    p2 = await seed.product(org, "SKU-P2")
    l2 = await seed.listing(p2, acc)

    _, items = await seed.order(acc, date(2026, 12, 1), [(l1, 2, 20000)])

    # Return in a different period, listing_id is null -> fallback via order item.
    await seed.sales_return(
        acc,
        date(2027, 1, 5),
        quantity=1,
        amount_minor=5000,
        order_item=items[0],
    )
    # listing_id is set -> takes priority over the order item's listing (P1).
    await seed.sales_return(
        acc,
        date(2027, 1, 6),
        quantity=1,
        amount_minor=7000,
        listing=l2,
        order_item=items[0],
    )
    # Unattributable return (no listing and no order item) is ignored.
    await seed.sales_return(
        acc, date(2027, 1, 7), quantity=1, amount_minor=9999
    )

    december = await api_client.get(
        LIST_URL, params={"date_from": "2026-12-01", "date_to": "2026-12-31"}
    )
    assert december.status_code == 200
    dec_items = december.json()["items"]
    assert len(dec_items) == 1
    assert dec_items[0]["internal_sku"] == "SKU-P1"
    assert dec_items[0]["returns_minor"] == 0
    assert dec_items[0]["units_sold_net"] == 2

    january = await api_client.get(
        LIST_URL,
        params={
            "date_from": "2027-01-01",
            "date_to": "2027-01-31",
            "sort": "internal_sku",
            "order": "asc",
        },
    )
    assert january.status_code == 200
    jan_items = {item["internal_sku"]: item for item in january.json()["items"]}
    assert set(jan_items) == {"SKU-P1", "SKU-P2"}

    p1_row = jan_items["SKU-P1"]
    assert p1_row["gross_revenue_minor"] == 0
    assert p1_row["returns_minor"] == 5000
    assert p1_row["net_revenue_minor"] == -5000
    assert p1_row["units_sold_gross"] == 0
    assert p1_row["units_returned"] == 1
    assert p1_row["units_sold_net"] == -1
    assert p1_row["return_rate_pct"] == 0.0
    assert p1_row["turnover_days"] is None

    p2_row = jan_items["SKU-P2"]
    assert p2_row["returns_minor"] == 7000
    assert p2_row["net_revenue_minor"] == -7000
    assert p2_row["units_returned"] == 1


async def test_filters_and_product_inclusion(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    ozon1 = await seed.account(org, "ozon", "Ozon 1")
    ozon2 = await seed.account(org, "ozon", "Ozon 2")
    wb = await seed.account(org, "wb", "WB 1")
    wh = await seed.warehouse(org)

    p1 = await seed.product(org, "P1")
    l1 = await seed.listing(p1, ozon1)
    await seed.order(ozon1, date(2026, 12, 2), [(l1, 1, 10000)])

    p2 = await seed.product(org, "P2")
    l2 = await seed.listing(p2, wb)
    await seed.order(wb, date(2026, 12, 2), [(l2, 2, 20000)])

    p3 = await seed.product(org, "P3")
    l3 = await seed.listing(p3, ozon1)
    await seed.order(ozon1, date(2026, 11, 20), [(l3, 1, 15000)])

    p4 = await seed.product(org, "P4")
    await seed.listing(p4, wb)

    p5 = await seed.product(org, "P5")
    l5 = await seed.listing(p5, ozon1)
    await seed.sales_return(
        ozon1, date(2026, 12, 3), quantity=1, amount_minor=500, listing=l5
    )

    p6 = await seed.product(org, "P6")
    l6 = await seed.listing(p6, wb)
    await seed.snapshot(wh, l6, date(2026, 11, 20), 7)

    p7 = await seed.product(org, "P7")
    l7 = await seed.listing(p7, ozon2)
    await seed.order(ozon2, date(2026, 12, 4), [(l7, 1, 5000)])

    params = {"date_from": "2026-12-01", "date_to": "2026-12-10"}

    all_resp = await api_client.get(
        LIST_URL, params={**params, "sort": "internal_sku", "order": "asc"}
    )
    assert all_resp.status_code == 200
    all_data = all_resp.json()
    assert all_data["total"] == 5
    by_sku = {item["internal_sku"]: item for item in all_data["items"]}
    assert set(by_sku) == {"P1", "P2", "P5", "P6", "P7"}
    assert by_sku["P6"]["stock_qty"] == 7
    assert by_sku["P6"]["turnover_days"] is None
    assert by_sku["P6"]["marketplaces"] == ["wb"]
    assert by_sku["P5"]["net_revenue_minor"] == -500
    assert by_sku["P5"]["return_rate_pct"] == 0.0
    assert by_sku["P5"]["turnover_days"] is None

    ozon_market = await api_client.get(
        LIST_URL, params={**params, "marketplace": "ozon"}
    )
    assert ozon_market.status_code == 200
    assert {
        item["internal_sku"] for item in ozon_market.json()["items"]
    } == {"P1", "P5", "P7"}

    wb_market = await api_client.get(LIST_URL, params={**params, "marketplace": "wb"})
    assert {
        item["internal_sku"] for item in wb_market.json()["items"]
    } == {"P2", "P6"}

    ozon1_filter = await api_client.get(
        LIST_URL, params={**params, "account_id": str(ozon1.id)}
    )
    assert {
        item["internal_sku"] for item in ozon1_filter.json()["items"]
    } == {"P1", "P5"}

    ozon2_filter = await api_client.get(
        LIST_URL, params={**params, "account_id": str(ozon2.id)}
    )
    assert [
        item["internal_sku"] for item in ozon2_filter.json()["items"]
    ] == ["P7"]

    narrower_period = await api_client.get(
        LIST_URL, params={"date_from": "2026-12-04", "date_to": "2026-12-10"}
    )
    assert {
        item["internal_sku"] for item in narrower_period.json()["items"]
    } == {"P6", "P7"}


async def test_product_aggregates_across_marketplaces(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    ozon = await seed.account(org, "ozon")
    wb = await seed.account(org, "wb")
    product = await seed.product(org, "SKU-MULTI")
    l_ozon = await seed.listing(product, ozon)
    l_wb = await seed.listing(product, wb)

    await seed.order(ozon, date(2026, 12, 1), [(l_ozon, 1, 10000)])
    await seed.order(wb, date(2026, 12, 2), [(l_wb, 2, 20000)])

    response = await api_client.get(
        LIST_URL, params={"date_from": "2026-12-01", "date_to": "2026-12-10"}
    )
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    item = response.json()["items"][0]
    assert item["marketplaces"] == ["ozon", "wb"]
    assert item["gross_revenue_minor"] == 30000
    assert item["units_sold_gross"] == 3
