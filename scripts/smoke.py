"""Black-box smoke check for the running API.

Usage: .\\.venv\\Scripts\\python.exe scripts/smoke.py [--base-url http://localhost:8000]
"""

from __future__ import annotations

import argparse
import json
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--as-of", default=None)
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    with httpx.Client(base_url=base, timeout=30.0) as client:
        health = client.get("/healthz")
        print("GET /healthz ->", health.status_code, health.text[:200])
        if health.status_code != 200:
            return 1

        payload: dict[str, object] = {}
        if args.as_of:
            payload["as_of"] = args.as_of
        sync = client.post("/api/v1/integrations/sync", json=payload)
        print("POST /api/v1/integrations/sync ->", sync.status_code)
        if sync.status_code != 200:
            print(sync.text[:1000])
            return 1
        sync_body = sync.json()
        print(json.dumps(sync_body, ensure_ascii=False)[:1000])

        products = client.get("/api/v1/products")
        print("GET /api/v1/products ->", products.status_code, "total:", products.json().get("total") if products.status_code == 200 else None)
        if products.status_code != 200:
            print(products.text[:1000])
            return 1

        analytics = client.get("/api/v1/analytics/products")
        print("GET /api/v1/analytics/products ->", analytics.status_code)
        if analytics.status_code != 200:
            print(analytics.text[:1000])
            return 1
        body = analytics.json()
        items = body.get("items", [])
        print("products in analytics:", len(items), "total:", body.get("total"))
        if items:
            first = items[0]
            print(
                "top product:",
                first.get("internal_sku"),
                "net_revenue_minor=",
                first.get("net_revenue_minor"),
                "contribution_profit_minor=",
                first.get("contribution_profit_minor"),
                "margin_pct=",
                first.get("margin_pct"),
            )
            detail = client.get(f"/api/v1/analytics/products/{first['product_id']}")
            print("GET product detail ->", detail.status_code)
            if detail.status_code != 200:
                print(detail.text[:1000])
                return 1
            dbody = detail.json()
            print(
                "detail: daily=",
                len(dbody.get("daily", [])),
                "by_marketplace=",
                len(dbody.get("by_marketplace", [])),
                "fee_breakdown=",
                len(dbody.get("fee_breakdown", [])),
            )

        sync_runs = client.get("/api/v1/sync-runs")
        print("GET /api/v1/sync-runs ->", sync_runs.status_code)
        if sync_runs.status_code != 200:
            print(sync_runs.text[:1000])
            return 1

        # Idempotency check: repeated sync should not increase raw/domain rows.
        before = client.get("/api/v1/analytics/products").json().get("total")
        repeat = client.post("/api/v1/integrations/sync", json=payload)
        after = client.get("/api/v1/analytics/products").json().get("total")
        print("repeat sync ->", repeat.status_code, "analytics total before/after:", before, after)
        if repeat.status_code != 200 or before != after:
            return 1

    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
