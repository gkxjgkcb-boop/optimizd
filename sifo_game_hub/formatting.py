"""Pure text-formatting helpers (no UI dependencies, fully testable)."""
from __future__ import annotations

from datetime import datetime, timezone

DEFAULT_UNITS = {"h": "h", "m": "m", "lt1": "<1m"}
DEFAULT_TIME_LABELS = {
    "just_now": "just now", "min_ago": "{n} min ago", "h_ago": "{n} h ago",
    "yesterday": "yesterday", "days_ago": "{n} days ago", "never": "Never",
}


def format_playtime(seconds: int | float | None, units: dict[str, str] | None = None) -> str:
    u = {**DEFAULT_UNITS, **(units or {})}
    seconds = max(0, int(seconds or 0))
    if seconds == 0:
        return f"0{u['m']}"
    if seconds < 60:
        return u["lt1"]
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}{u['m']}"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}{u['h']} {minutes}{u['m']}"


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO timestamp; naive values are treated as UTC (SQLite CURRENT_TIMESTAMP)."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def format_date(value: str | None, empty: str = "—") -> str:
    parsed = parse_timestamp(value)
    return parsed.astimezone().strftime("%Y-%m-%d") if parsed else empty


def relative_time(value: str | None, now: datetime | None = None, empty: str | None = None,
                  labels: dict[str, str] | None = None) -> str:
    text = {**DEFAULT_TIME_LABELS, **(labels or {})}
    parsed = parse_timestamp(value)
    if parsed is None:
        return text["never"] if empty is None else empty
    now = now or datetime.now(timezone.utc)
    seconds = max(0.0, (now - parsed).total_seconds())
    if seconds < 60:
        return text["just_now"]
    if seconds < 3600:
        return text["min_ago"].format(n=int(seconds // 60))
    if seconds < 86400:
        return text["h_ago"].format(n=int(seconds // 3600))
    days = int(seconds // 86400)
    if days == 1:
        return text["yesterday"]
    if days < 30:
        return text["days_ago"].format(n=days)
    return format_date(value)


def greeting_key(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "afternoon"
    if 18 <= hour < 22:
        return "evening"
    return "welcome"


def shorten(text: str, limit: int) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: max(1, limit - 1)].rstrip() + "…"


def format_bytes(value: int | float | None, unavailable: str = "Unavailable") -> str:
    if not isinstance(value, (int, float)):
        return unavailable
    return f"{value / (1024 ** 3):.1f} GB"


def format_size(value: int | float | None) -> str:
    """Human-readable size: 0 B, 12 KB, 3.4 MB, 1.2 GB."""
    size = max(0.0, float(value or 0))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.0f} KB" if unit == "KB" else f"{size:.1f} {unit}"
        size /= 1024
    return "0 B"
