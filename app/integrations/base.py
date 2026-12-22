from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class MarketplaceAdapter(ABC):
    """Unified interface for pulling marketplace entities.

    All returned dicts are JSON-serializable and use string dates/timestamps (ISO-8601)
    so that they can be stored verbatim as raw event payloads.
    """

    marketplace: str
    account_name: str
    external_account_id: str

    @abstractmethod
    def fetch_products(self) -> list[dict[str, Any]]:
        """Catalog products (shared organization catalog)."""

    @abstractmethod
    def fetch_listings(self) -> list[dict[str, Any]]:
        """Account-specific product listings."""

    @abstractmethod
    def fetch_orders(self) -> list[dict[str, Any]]:
        """Orders with nested line items (`items`)."""

    @abstractmethod
    def fetch_returns(self) -> list[dict[str, Any]]:
        """Sales returns linked to order items/listings."""

    @abstractmethod
    def fetch_finance_operations(self) -> list[dict[str, Any]]:
        """Finance operations (fees, advertising, compensations, payouts)."""

    @abstractmethod
    def fetch_stock_snapshots(self) -> list[dict[str, Any]]:
        """Daily stock snapshots per warehouse/listing."""

    @abstractmethod
    def fetch_purchase_receipts(self) -> list[dict[str, Any]]:
        """Purchase receipts with nested lines (org-level, idempotent by document_no)."""
