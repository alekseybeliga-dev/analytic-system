from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from helpers import Seed, utc_dt

LIST_URL = "/api/v1/analytics/products"


async def _seed_sorting_dataset(seed: Seed):
    org = await seed.organization()
    acc = await seed.account(org)
    wh = await seed.warehouse(org)
    supplier = await seed.supplier(org)

    products = {}
    listings = {}
    for sku in ["SKU-A", "SKU-B", "SKU-C", "SKU-D"]:
        product = await seed.product(org, sku)
        products[sku] = product
        listings[sku] = await seed.listing(product, acc)

    await seed.receipt(
        org,
        supplier,
        utc_dt(2026, 12, 1),
        [
            (products["SKU-A"], 100, 100000),
            (products["SKU-B"], 100, 100000),
            (products["SKU-D"], 100, 100000),
        ],
    )
    await seed.order(acc, date(2026, 12, 1), [(listings["SKU-A"], 2, 20000)])
    await seed.order(acc, date(2026, 12, 1), [(listings["SKU-B"], 1, 10000)])
    await seed.order(acc, date(2026, 12, 1), [(listings["SKU-D"], 3, 30000)])

    await seed.snapshot(wh, listings["SKU-A"], date(2026, 12, 5), 10)
    await seed.snapshot(wh, listings["SKU-B"], date(2026, 12, 5), 20)
    await seed.snapshot(wh, listings["SKU-C"], date(2026, 12, 5), 5)
    await seed.snapshot(wh, listings["SKU-D"], date(2026, 12, 5), 1)
    return org, acc, products


async def test_sorting_nulls_last_and_pagination(db_session, api_client):
    seed = Seed(db_session)
    await _seed_sorting_dataset(seed)
    params = {"date_from": "2026-12-01", "date_to": "2026-12-10"}

    async def skus(**extra):
        response = await api_client.get(LIST_URL, params={**params, **extra})
        assert response.status_code == 200
        return response.json()

    default_data = await skus()
    assert [i["internal_sku"] for i in default_data["items"]] == [
        "SKU-D",
        "SKU-A",
        "SKU-B",
        "SKU-C",
    ]
    assert default_data["total"] == 4

    turnover_asc = await skus(sort="turnover_days", order="asc")
    assert [i["internal_sku"] for i in turnover_asc["items"]] == [
        "SKU-D",
        "SKU-A",
        "SKU-B",
        "SKU-C",
    ]
    assert turnover_asc["items"][0]["turnover_days"] == 3.3
    assert turnover_asc["items"][-1]["turnover_days"] is None

    turnover_desc = await skus(sort="turnover_days", order="desc")
    assert [i["internal_sku"] for i in turnover_desc["items"]] == [
        "SKU-B",
        "SKU-A",
        "SKU-D",
        "SKU-C",
    ]
    assert turnover_desc["items"][-1]["turnover_days"] is None

    net_asc = await skus(sort="net_revenue_minor", order="asc")
    assert [i["internal_sku"] for i in net_asc["items"]] == [
        "SKU-C",
        "SKU-B",
        "SKU-A",
        "SKU-D",
    ]

    units_asc = await skus(sort="units_sold_net", order="asc")
    assert [i["internal_sku"] for i in units_asc["items"]] == [
        "SKU-C",
        "SKU-B",
        "SKU-A",
        "SKU-D",
    ]

    sku_asc = await skus(sort="internal_sku", order="asc")
    assert [i["internal_sku"] for i in sku_asc["items"]] == [
        "SKU-A",
        "SKU-B",
        "SKU-C",
        "SKU-D",
    ]
    sku_desc = await skus(sort="internal_sku", order="desc")
    assert [i["internal_sku"] for i in sku_desc["items"]] == [
        "SKU-D",
        "SKU-C",
        "SKU-B",
        "SKU-A",
    ]

    page1 = await skus(limit=2, offset=0)
    assert [i["internal_sku"] for i in page1["items"]] == ["SKU-D", "SKU-A"]
    assert page1["total"] == 4
    page2 = await skus(limit=2, offset=2)
    assert [i["internal_sku"] for i in page2["items"]] == ["SKU-B", "SKU-C"]
    assert page2["total"] == 4
    beyond = await skus(limit=2, offset=10)
    assert beyond["items"] == []
    assert beyond["total"] == 4


async def test_default_period_and_date_validation(db_session, api_client):
    seed = Seed(db_session)
    org = await seed.organization()
    acc = await seed.account(org)

    msk = timezone(timedelta(hours=3))
    today = datetime.now(msk).date()

    p_today = await seed.product(org, "TODAY")
    l_today = await seed.listing(p_today, acc)
    await seed.order(acc, today, [(l_today, 1, 1000)])

    p_old = await seed.product(org, "OLD")
    l_old = await seed.listing(p_old, acc)
    await seed.order(acc, today - timedelta(days=30), [(l_old, 1, 2000)])

    response = await api_client.get(LIST_URL)
    assert response.status_code == 200
    data = response.json()
    assert data["period"] == {
        "date_from": (today - timedelta(days=29)).isoformat(),
        "date_to": today.isoformat(),
    }
    assert [item["internal_sku"] for item in data["items"]] == ["TODAY"]

    invalid_list = await api_client.get(
        LIST_URL, params={"date_from": "2026-12-10", "date_to": "2026-12-01"}
    )
    assert invalid_list.status_code == 400
    assert invalid_list.json() == {"detail": "date_from must be <= date_to"}

    invalid_detail = await api_client.get(
        f"/api/v1/analytics/products/{p_today.id}",
        params={"date_from": "2026-12-10", "date_to": "2026-12-01"},
    )
    assert invalid_detail.status_code == 400
    assert invalid_detail.json() == {"detail": "date_from must be <= date_to"}

    unknown = await api_client.get(
        f"/api/v1/analytics/products/{uuid4()}",
        params={"date_from": "2026-12-01", "date_to": "2026-12-10"},
    )
    assert unknown.status_code == 404
    assert unknown.json() == {"detail": "Product not found"}

    # Invalid enum values remain FastAPI 422 validation errors.
    bad_sort = await api_client.get(LIST_URL, params={"sort": "unknown"})
    assert bad_sort.status_code == 422
    assert (await api_client.get(LIST_URL, params={"limit": 0})).status_code == 422
