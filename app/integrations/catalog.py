from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CATALOG_PATH = (
    Path(__file__).resolve().parents[2] / "fixtures" / "mock_marketplaces" / "catalog.json"
)


@lru_cache
def load_catalog() -> dict[str, Any]:
    with CATALOG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def account_config(marketplace: str) -> dict[str, Any]:
    for account in load_catalog()["accounts"]:
        if account["marketplace"] == marketplace:
            return account
    raise ValueError(f"Unknown marketplace: {marketplace}")


def warehouse_config(marketplace: str) -> dict[str, Any]:
    for warehouse in load_catalog()["warehouses"]:
        if warehouse.get("marketplace") == marketplace:
            return warehouse
    raise ValueError(f"No warehouse configured for marketplace: {marketplace}")


def listing_external_sku(marketplace: str, product_index: int) -> str:
    """Deterministic external SKU for a 1-based product index."""
    if marketplace == "ozon":
        return f"OZ-{1000 + product_index}"
    if marketplace == "wb":
        return f"WB-{2000 + product_index}"
    raise ValueError(f"Unknown marketplace: {marketplace}")


def product_listings(product: dict[str, Any], product_index: int) -> list[dict[str, Any]]:
    listings: list[dict[str, Any]] = []
    for marketplace in product.get("marketplaces", []):
        external_sku = listing_external_sku(marketplace, product_index)
        listings.append(
            {
                "marketplace": marketplace,
                "external_sku": external_sku,
                "external_product_id": external_sku.lower(),
                "barcode": f"460{product_index:04d}{1000000 + product_index * 37:07d}"[:13],
                "product_internal_sku": product["internal_sku"],
                "status": product.get("status", "active"),
            }
        )
    return listings


def all_listings() -> list[dict[str, Any]]:
    listings: list[dict[str, Any]] = []
    for index, product in enumerate(load_catalog()["products"], start=1):
        listings.extend(product_listings(product, index))
    return listings
