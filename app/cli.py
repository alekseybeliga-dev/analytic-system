from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from typing import Any

from app.core.db import AsyncSessionLocal, engine
from app.integrations.timeutils import moscow_today
from app.modules.marketplaces.service import sync_marketplaces


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"invalid date {value!r}, expected YYYY-MM-DD"
        ) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sync_parser = subparsers.add_parser(
        "sync-mock", help="Bootstrap mock catalog and sync marketplace data"
    )
    sync_parser.add_argument(
        "--as-of",
        dest="as_of",
        type=_parse_date,
        default=None,
        help="Anchor date YYYY-MM-DD (default: today in Europe/Moscow)",
    )
    sync_parser.add_argument(
        "--marketplace",
        choices=["ozon", "wb", "all"],
        default="all",
        help="Marketplace to sync (default: all)",
    )
    return parser


async def _run_sync(marketplace: str | None, as_of: date) -> dict[str, Any]:
    async with AsyncSessionLocal() as session:
        results = await sync_marketplaces(
            session,
            marketplace=marketplace,
            as_of=as_of,
            commit=True,
        )
    runs = [
        {
            "sync_run_id": str(result.sync_run_id),
            "account_id": str(result.account_id),
            "marketplace": result.marketplace,
            "status": result.status,
            "stats": result.stats,
            "error_text": result.error_text,
        }
        for result in results
    ]
    status = (
        "completed"
        if runs and all(run["status"] == "completed" for run in runs)
        else "failed"
    )
    return {"status": status, "as_of": as_of.isoformat(), "runs": runs}


async def main_async(args: argparse.Namespace) -> int:
    if args.command != "sync-mock":
        print(json.dumps({"status": "failed", "error": "unknown command"}))
        return 1
    as_of = args.as_of or moscow_today()
    marketplace = None if args.marketplace == "all" else args.marketplace
    try:
        payload = await _run_sync(marketplace, as_of)
    except Exception as exc:  # noqa: BLE001 - CLI reports failure
        print(
            json.dumps(
                {
                    "status": "failed",
                    "as_of": as_of.isoformat(),
                    "error": f"{type(exc).__name__}: {exc}",
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "completed" else 1


async def _main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return await main_async(args)
    finally:
        await engine.dispose()


def main() -> None:
    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
