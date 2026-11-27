from datetime import datetime, timedelta, timezone

from sifo_game_hub.formatting import (format_bytes, format_date, format_playtime, greeting_key,
                                      relative_time, shorten)

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)


def iso(**delta):
    return (NOW - timedelta(**delta)).isoformat()


def test_playtime():
    assert [format_playtime(s) for s in (0, None, 30, 60, 3599, 3600, 7500, -4)] == \
        ["0m", "0m", "<1m", "1m", "59m", "1h 0m", "2h 5m", "0m"]


def test_relative_time():
    assert relative_time(None) == "Never"
    assert relative_time("garbage") == "Never"
    assert relative_time(iso(seconds=10), NOW) == "just now"
    assert relative_time(iso(minutes=5), NOW) == "5 min ago"
    assert relative_time(iso(hours=3), NOW) == "3 h ago"
    assert relative_time(iso(days=1, hours=2), NOW) == "yesterday"
    assert relative_time(iso(days=9), NOW) == "9 days ago"
    assert relative_time(iso(days=90), NOW).startswith("2026-")
    assert relative_time("2026-11-25 11:00:00", NOW) == "1 h ago"   # SQLite CURRENT_TIMESTAMP format
    assert relative_time((NOW + timedelta(hours=1)).isoformat(), NOW) == "just now"


def test_misc():
    assert [greeting_key(h) for h in (8, 14, 20, 2)] == ["morning", "afternoon", "evening", "welcome"]
    assert format_date(None) == "—" and format_date("2026-11-25 10:00:00").startswith("2026-")
    assert relative_time(None, empty="-") == "-"
    assert shorten("abcdef", 4) == "abc…" and shorten("abc", 4) == "abc"
    assert format_bytes(1024 ** 3) == "1.0 GB" and format_bytes(None) == "Unavailable"
