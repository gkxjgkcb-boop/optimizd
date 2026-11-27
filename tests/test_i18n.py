import re
from pathlib import Path

from sifo_game_hub import i18n
from sifo_game_hub.locales import EN, STRINGS

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def test_all_languages_have_identical_keys_and_placeholders():
    for code, table in STRINGS.items():
        assert set(table) == set(EN), (code, set(EN) ^ set(table))
        for key, text in table.items():
            assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(EN[key])), (code, key)
            assert text.strip(), (code, key)


def test_every_key_used_in_code_exists():
    used = set()
    for path in Path(__file__).resolve().parent.parent.joinpath("sifo_game_hub").rglob("*.py"):
        used |= set(re.findall(r"""\bt\(\s*["']([\w.\- ]+)["']""", path.read_text(encoding="utf-8")))
    assert used, "no translation keys found"
    assert used <= set(EN), used - set(EN)


def test_translation_switching_and_fallback():
    try:
        i18n.set_language("fr")
        assert i18n.t("nav.Home") == "Accueil"
        assert i18n.t("toast.running", name="X") == "X est déjà en cours d'exécution."
        i18n.set_language("ar")
        assert i18n.is_rtl() and i18n.anchor() == "e" and i18n.side("left") == "right" and i18n.justify() == "right"
        i18n.set_language("xx")                               # unknown language -> English
        assert i18n.get_language() == "en" and not i18n.is_rtl() and i18n.anchor() == "w"
        assert i18n.side("left") == "left"
    finally:
        i18n.set_language("en")


def test_localized_formatting():
    try:
        i18n.set_language("fr")
        assert i18n.playtime(7500) == "2 h 5 min"
        assert i18n.ago(None) == "Jamais"
        i18n.set_language("ar")
        assert i18n.playtime(7500) == "2 س 5 د"
        i18n.set_language("en")
        assert i18n.playtime(7500) == "2h 5m" and i18n.greeting(8) == "Good morning"
    finally:
        i18n.set_language("en")


def test_dynamic_keys_built_in_the_ui_exist():
    import pytest
    pytest.importorskip("customtkinter")
    from sifo_game_hub.ui.app import NAV, NAV_PREFS
    from sifo_game_hub.ui.pages.library import SORT_KEYS
    from sifo_game_hub.ui.pages.settings import THEMES
    keys = {f"nav.{name}" for name, _ in (*NAV, *NAV_PREFS)} | {f"sort.{k}" for k in SORT_KEYS}
    keys |= {f"set.theme.{name}" for name in THEMES} | {f"validate.{c}" for c in ("empty", "not_found", "unsupported")}
    keys |= {f"greet.{g}" for g in ("morning", "afternoon", "evening", "welcome")}
    assert keys <= set(EN), keys - set(EN)
