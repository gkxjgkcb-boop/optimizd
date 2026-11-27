"""Tiny translation layer: English, French and Arabic (right-to-left)."""
from __future__ import annotations

import os

from .formatting import format_playtime, greeting_key, relative_time
from .locales import STRINGS

LANGUAGES = {"en": "English", "fr": "Français", "ar": "العربية"}
RTL_LANGUAGES = {"ar"}
_current = "en"


def set_language(code: str) -> str:
    global _current
    _current = code if code in STRINGS else "en"
    return _current


def get_language() -> str:
    return _current


def is_rtl() -> bool:
    return _current in RTL_LANGUAGES


def t(key: str, **values) -> str:
    text = STRINGS[_current].get(key)
    if text is None:
        text = STRINGS["en"][key]          # unknown key raises KeyError: caught by tests
    return text.format(**values) if values else text


# ---- layout helpers: mirror alignment for right-to-left languages ----
def anchor() -> str:
    return "e" if is_rtl() else "w"


def side(name: str) -> str:
    if is_rtl():
        return {"left": "right", "right": "left"}.get(name, name)
    return name


def justify() -> str:
    return "right" if is_rtl() else "left"


# ---- localized formatting ----
def playtime(seconds) -> str:
    return format_playtime(seconds, {"h": t("unit.h"), "m": t("unit.m"), "lt1": t("unit.lt1")})


def ago(value) -> str:
    labels = {key: t(f"time.{key}") for key in
              ("just_now", "min_ago", "h_ago", "yesterday", "days_ago", "never")}
    return relative_time(value, labels=labels)


def greeting(hour: int) -> str:
    return t(f"greet.{greeting_key(hour)}")


def detect_language() -> str:
    """Pick the OS display language when the user has not chosen one yet."""
    if os.name == "nt":
        try:
            import ctypes
            primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF  # type: ignore[attr-defined]
            return {0x01: "ar", 0x0C: "fr"}.get(primary, "en")
        except (AttributeError, OSError):
            return "en"
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        prefix = os.environ.get(var, "")[:2].lower()
        if prefix in STRINGS:
            return prefix
    return "en"
