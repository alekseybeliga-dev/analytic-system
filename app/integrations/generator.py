from __future__ import annotations

import hashlib
import math
import random
from datetime import date, timedelta
from typing import Any

from app.integrations.catalog import (
    load_catalog,
    product_listings,
    warehouse_config,
)
from app.integrations.timeutils import moscow_datetime_to_iso_utc

WINDOW_DAYS = 45
RETURN_REASONS = [
    "Не подошёл размер",
    "Брак при доставке",
    "Не соответствует описанию",
    "Передумал покупатель",
]
PURCHASE_EPOCH = date(2026, 1, 1)
PURCHASE_INTERVAL_DAYS = 15


def make_rng(*parts: object) -> random.Random:
    """Stable RNG seeded from a key (never from Python's salted hash())."""
    key = "|".join(str(part) for part in parts)
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class MockMarketplaceDataGenerator:
    """Deterministic mock dataset for one marketplace account.

    Order/return/finance/stock data for a calendar day depends only on that day
    (and marketplace), never on ``as_of``; ``as_of`` only defines the visible
    history window ``[as_of - 44, as_of]`` and the visibility cut for returns.
    """

    def __init__(self, marketplace: str, as_of: date) -> None:
        self.marketplace = marketplace
        self.as_of = as_of
        self.catalog = load_catalog()
        self.products: list[dict[str, Any]] = self.catalog["products"]
        self.product_by_sku = {p["internal_sku"]: p for p in self.products}
        self.product_index = {
            p["internal_sku"]: idx for idx, p in enumerate(self.products, start=1)
        }
        self.order_prefix = "OZ" if marketplace == "ozon" else "WB"
        self.warehouse_key = warehouse_config(marketplace)["key"]
        self.account_listings = [
            listing
            for idx, product in enumerate(self.products, start=1)
            for listing in product_listings(product, idx)
            if listing["marketplace"] == marketplace
        ]
        self.account_listings.sort(key=lambda item: item["external_sku"])
        self.listing_by_sku = {item["external_sku"]: item for item in self.account_listings}
        self.dates: list[date] = [
            as_of - timedelta(days=offset) for offset in range(WINDOW_DAYS - 1, -1, -1)
        ]
        self._orders: list[dict[str, Any]] | None = None
        self._returns: list[dict[str, Any]] | None = None
        self._finance_operations: list[dict[str, Any]] | None = None

    # ------------------------------------------------------------------ catalog
    def fetch_products(self) -> list[dict[str, Any]]:
        return [
            {
                "internal_sku": product["internal_sku"],
                "name": product["name"],
                "brand": product["brand"],
                "category": product["category"],
                "status": product["status"],
            }
            for product in self.products
        ]

    def fetch_listings(self) -> list[dict[str, Any]]:
        return [dict(listing) for listing in self.account_listings]

    # ------------------------------------------------------------------- orders
    def _generate_day_orders(self, day: date) -> list[dict[str, Any]]:
        rng = make_rng("orders", self.marketplace, day.isoformat())
        count = rng.choices([0, 1, 2], weights=[1, 5, 4], k=1)[0]
        orders: list[dict[str, Any]] = []
        for number in range(1, count + 1):
            suffix = f"{day:%Y%m%d}-{number:02d}"
            external_order_id = f"{self.order_prefix}-{suffix}"
            status = "cancelled" if rng.random() < 0.08 else "delivered"
            item_count = rng.randint(1, 2)
            chosen = rng.sample(self.account_listings, k=item_count)
            hour = rng.randint(8, 21)
            minute = rng.randint(0, 59)
            items: list[dict[str, Any]] = []
            for listing in chosen:
                product = self.product_by_sku[listing["product_internal_sku"]]
                quantity = rng.choices([1, 2], weights=[3, 1], k=1)[0]
                factor = 0.95 + rng.random() * 0.10
                unit_price = max(1000, int(round(product["base_price_minor"] * factor / 100.0)) * 100)
                discount = 0
                if rng.random() < 0.20:
                    discount = int(round(unit_price * quantity * 0.05 / 100.0)) * 100
                gross = quantity * unit_price - discount
                items.append(
                    {
                        "listing_external_sku": listing["external_sku"],
                        "product_internal_sku": product["internal_sku"],
                        "quantity": quantity,
                        "unit_price_minor": unit_price,
                        "discount_minor": discount,
                        "gross_amount_minor": gross,
                    }
                )
            orders.append(
                {
                    "external_order_id": external_order_id,
                    "ordered_at": moscow_datetime_to_iso_utc(day, hour, minute),
                    "business_date": day.isoformat(),
                    "status": status,
                    "currency": "RUB",
                    "total_amount_minor": sum(item["gross_amount_minor"] for item in items),
                    "items": items,
                }
            )
        return orders

    def fetch_orders(self) -> list[dict[str, Any]]:
        if self._orders is None:
            orders: list[dict[str, Any]] = []
            for day in self.dates:
                orders.extend(self._generate_day_orders(day))
            orders.sort(key=lambda order: order["external_order_id"])
            self._orders = orders
        return self._orders

    # ------------------------------------------------------------------ returns
    def fetch_returns(self) -> list[dict[str, Any]]:
        if self._returns is not None:
            return self._returns
        returns: list[dict[str, Any]] = []
        for order in self.fetch_orders():
            if order["status"] == "cancelled":
                continue
            order_day = date.fromisoformat(order["business_date"])
            date_suffix = order["external_order_id"].split("-", 1)[1]
            for idx, item in enumerate(order["items"], start=1):
                product = self.product_by_sku[item["product_internal_sku"]]
                rng = make_rng(
                    "return",
                    self.marketplace,
                    order["external_order_id"],
                    item["listing_external_sku"],
                )
                if rng.random() >= product["return_rate"]:
                    continue
                offset = rng.randint(1, 4)
                return_day = order_day + timedelta(days=offset)
                if return_day > self.as_of:
                    continue
                unit_gross = item["gross_amount_minor"] // item["quantity"]
                quantity = 1
                reason = rng.choice(RETURN_REASONS)
                returns.append(
                    {
                        "external_return_id": f"RET-{self.order_prefix}-{date_suffix}-{idx}",
                        "order_external_id": order["external_order_id"],
                        "item_external_id": (
                            f"{order['external_order_id']}:{item['listing_external_sku']}"
                        ),
                        "listing_external_sku": item["listing_external_sku"],
                        "returned_at": moscow_datetime_to_iso_utc(return_day, 12, 0),
                        "business_date": return_day.isoformat(),
                        "quantity": quantity,
                        "amount_minor": unit_gross * quantity,
                        "reason": reason,
                    }
                )
        returns.sort(key=lambda item: item["external_return_id"])
        self._returns = returns
        return returns

    # -------------------------------------------------------- finance operations
    def _order_finance_operations(self, order: dict[str, Any]) -> list[dict[str, Any]]:
        if order["status"] == "cancelled":
            return []
        operations: list[dict[str, Any]] = []
        order_day = date.fromisoformat(order["business_date"])
        date_suffix = order["external_order_id"].split("-", 1)[1]
        occurred_at = moscow_datetime_to_iso_utc(order_day, 22, 0)
        for idx, item in enumerate(order["items"], start=1):
            listing = self.listing_by_sku[item["listing_external_sku"]]
            product = self.product_by_sku[item["product_internal_sku"]]
            gross = item["gross_amount_minor"]
            quantity = item["quantity"]
            base_id = f"FIN-{self.order_prefix}-{date_suffix}-{idx}"

            def add(category: str, suffix: str, amount: int) -> None:
                operations.append(
                    {
                        "external_id": f"{base_id}-{suffix}",
                        "category": category,
                        "occurred_at": occurred_at,
                        "business_date": order_day.isoformat(),
                        "amount_minor": amount,
                        "currency": "RUB",
                        "affects_pnl": True,
                        "listing_external_sku": listing["external_sku"],
                        "order_external_id": order["external_order_id"],
                    }
                )

            add("commission", "COM", -int(round(gross * product["commission_rate"])))
            add("logistics", "LOG", -int(product["logistics_minor"]) * quantity)
            add("acquiring", "ACQ", -max(1, int(round(gross * 0.01))))

            rng = make_rng(
                "finance",
                self.marketplace,
                order["external_order_id"],
                item["listing_external_sku"],
            )
            if rng.random() < 0.30:
                advertising = max(1, int(round(gross * (0.02 + rng.random() * 0.03))))
                add("advertising", "ADV", -advertising)
            if rng.random() < 0.04:
                penalty = 3000 + rng.randint(0, 7) * 1000
                add("penalty", "PEN", -penalty)
        return operations

    def _non_order_finance_operations(self) -> list[dict[str, Any]]:
        operations: list[dict[str, Any]] = []
        first_listing = self.account_listings[0]["external_sku"]
        for day in self.dates:
            day_iso = day.isoformat()
            day_compact = f"{day:%Y%m%d}"
            if (day - PURCHASE_EPOCH).days % 7 == 0:
                occurred_at = moscow_datetime_to_iso_utc(day, 23, 30)
                for listing in self.account_listings:
                    rng = make_rng(
                        "storage", self.marketplace, listing["external_sku"], day_iso
                    )
                    amount = -(1500 + rng.randint(0, 25) * 100)
                    operations.append(
                        {
                            "external_id": (
                                f"FIN-{self.order_prefix}-ST-"
                                f"{listing['external_sku']}-{day_compact}"
                            ),
                            "category": "storage",
                            "occurred_at": occurred_at,
                            "business_date": day_iso,
                            "amount_minor": amount,
                            "currency": "RUB",
                            "affects_pnl": True,
                            "listing_external_sku": listing["external_sku"],
                            "order_external_id": None,
                        }
                    )
            if day.day in (1, 15):
                operations.append(
                    {
                        "external_id": f"FIN-{self.order_prefix}-COMP-{day_compact}",
                        "category": "compensation",
                        "occurred_at": moscow_datetime_to_iso_utc(day, 18, 0),
                        "business_date": day_iso,
                        "amount_minor": 150000,
                        "currency": "RUB",
                        "affects_pnl": True,
                        "listing_external_sku": first_listing,
                        "order_external_id": None,
                    }
                )
            if day.day in (10, 25):
                rng = make_rng("payout", self.marketplace, day_iso)
                amount = -(500000 + rng.randint(0, 5) * 50000)
                operations.append(
                    {
                        "external_id": f"FIN-{self.order_prefix}-PAYOUT-{day_compact}",
                        "category": "payout",
                        "occurred_at": moscow_datetime_to_iso_utc(day, 12, 0),
                        "business_date": day_iso,
                        "amount_minor": amount,
                        "currency": "RUB",
                        "affects_pnl": False,
                        "listing_external_sku": None,
                        "order_external_id": None,
                    }
                )
        return operations

    def fetch_finance_operations(self) -> list[dict[str, Any]]:
        if self._finance_operations is None:
            operations: list[dict[str, Any]] = []
            for order in self.fetch_orders():
                operations.extend(self._order_finance_operations(order))
            operations.extend(self._non_order_finance_operations())
            operations.sort(
                key=lambda item: (item["business_date"], item["external_id"])
            )
            self._finance_operations = operations
        return self._finance_operations

    # ------------------------------------------------------------------- stocks
    def fetch_stock_snapshots(self) -> list[dict[str, Any]]:
        snapshots: list[dict[str, Any]] = []
        for day in self.dates:
            day_iso = day.isoformat()
            for listing in self.account_listings:
                rng = make_rng(
                    "stock", self.marketplace, listing["external_sku"], day_iso
                )
                quantity = 20 + rng.randint(0, 80)
                reserved = rng.randint(0, min(5, max(0, quantity - 1)))
                in_transit = rng.randint(0, 12)
                snapshots.append(
                    {
                        "warehouse_key": self.warehouse_key,
                        "listing_external_sku": listing["external_sku"],
                        "snapshot_date": day_iso,
                        "quantity": quantity,
                        "reserved_qty": reserved,
                        "in_transit_qty": in_transit,
                    }
                )
        snapshots.sort(
            key=lambda item: (item["snapshot_date"], item["listing_external_sku"])
        )
        return snapshots

    # ---------------------------------------------------------------- purchases
    def fetch_purchase_receipts(self) -> list[dict[str, Any]]:
        suppliers = self.catalog["suppliers"]
        window_start = self.as_of - timedelta(days=WINDOW_DAYS - 1)
        k_min = math.ceil((window_start - PURCHASE_EPOCH).days / PURCHASE_INTERVAL_DAYS)
        k_max = math.floor((self.as_of - PURCHASE_EPOCH).days / PURCHASE_INTERVAL_DAYS)
        receipts: list[dict[str, Any]] = []
        for k in range(k_min, k_max + 1):
            bucket_date = PURCHASE_EPOCH + timedelta(days=k * PURCHASE_INTERVAL_DAYS)
            document_no = f"PR-{bucket_date:%Y%m%d}"
            supplier_name = suppliers[k % len(suppliers)]
            lines: list[dict[str, Any]] = []
            for product in self.products:
                rng = make_rng("receipt", document_no, product["internal_sku"])
                quantity = rng.randint(20, 60)
                factor = 0.95 + rng.random() * 0.10
                unit_cost = max(1, int(round(product["cost_minor"] * factor)))
                lines.append(
                    {
                        "product_internal_sku": product["internal_sku"],
                        "quantity": quantity,
                        "unit_cost_minor": unit_cost,
                        "currency": "RUB",
                        "amount_base_minor": quantity * unit_cost,
                    }
                )
            receipts.append(
                {
                    "document_no": document_no,
                    "supplier_name": supplier_name,
                    "received_at": moscow_datetime_to_iso_utc(bucket_date, 10, 0),
                    "currency": "RUB",
                    "exchange_rate": "1.000000",
                    "status": "posted",
                    "lines": lines,
                }
            )
        receipts.sort(key=lambda item: item["document_no"])
        return receipts
