from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")


def moscow_today() -> date:
    return datetime.now(MOSCOW).date()


def to_iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def moscow_datetime_to_iso_utc(day: date, hour: int = 12, minute: int = 0) -> str:
    local = datetime.combine(day, time(hour=hour, minute=minute), tzinfo=MOSCOW)
    return to_iso_utc(local)


def parse_iso_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed
