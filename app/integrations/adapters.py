from __future__ import annotations

from datetime import date
from typing import Any

from app.integrations.base import MarketplaceAdapter
from app.integrations.catalog import account_config
from app.integrations.generator import MockMarketplaceDataGenerator
from app.integrations.timeutils import moscow_today


class MockMarketplaceAdapter(MarketplaceAdapter):
    """Shared mock adapter implementation parameterised by marketplace code."""

    marketplace: str

    def __init__(self, as_of: date | None = None) -> None:
        self.as_of = as_of or moscow_today()
        config = account_config(self.marketplace)
        self.account_name = config["name"]
        self.external_account_id = config["external_account_id"]
        self._generator = MockMarketplaceDataGenerator(self.marketplace, self.as_of)

    def fetch_products(self) -> list[dict[str, Any]]:
        return self._generator.fetch_products()

    def fetch_listings(self) -> list[dict[str, Any]]:
        return self._generator.fetch_listings()

    def fetch_orders(self) -> list[dict[str, Any]]:
        return self._generator.fetch_orders()

    def fetch_returns(self) -> list[dict[str, Any]]:
        return self._generator.fetch_returns()

    def fetch_finance_operations(self) -> list[dict[str, Any]]:
        return self._generator.fetch_finance_operations()

    def fetch_stock_snapshots(self) -> list[dict[str, Any]]:
        return self._generator.fetch_stock_snapshots()

    def fetch_purchase_receipts(self) -> list[dict[str, Any]]:
        return self._generator.fetch_purchase_receipts()


class MockOzonAdapter(MockMarketplaceAdapter):
    marketplace = "ozon"


class MockWbAdapter(MockMarketplaceAdapter):
    marketplace = "wb"


def build_mock_adapter(marketplace: str, as_of: date | None = None) -> MarketplaceAdapter:
    if marketplace == "ozon":
        return MockOzonAdapter(as_of=as_of)
    if marketplace == "wb":
        return MockWbAdapter(as_of=as_of)
    raise ValueError(f"Unsupported marketplace: {marketplace}")
