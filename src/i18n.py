"""
Game language switch (Korean / English).

- The language comes from GAME_LANGUAGE (Korean | English) in .env, the environment, or MAFIA_OVERRIDES.
- Every piece of text the game shows or sends to a model lives in locales/text.json
  as {key: {"ko": ..., "en": ...}}. Code only refers to keys: t("night.kill", name=...).
- Longer prompt files live next to each other in prompts/: rules_ko.json / rules_en.json, etc.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT_PATH = os.path.join(ROOT, "locales", "text.json")
CODES = {"korean": "ko", "ko": "ko", "english": "en", "en": "en"}
NAMES = {"ko": "Korean", "en": "English"}

_table = None


def code(language=None):
    """'Korean' / 'English' / 'ko' / 'en' -> 'ko' | 'en' (default: GAME_LANGUAGE, then Korean)"""
    if language is None:
        language = os.getenv("GAME_LANGUAGE", "Korean")
    return CODES.get(str(language).strip().lower(), "en")


def name(language=None):
    """-> 'Korean' | 'English' (the key the upstream templates use)"""
    return NAMES[code(language)]


def _load():
    global _table
    if _table is None:
        with open(TEXT_PATH, encoding="utf-8") as f:
            _table = json.load(f)
    return _table


def t(key, lang=None, **kw):
    """Text for key in the current language. Missing language falls back to English, then Korean."""
    row = _load().get(key)
    if row is None:
        return key
    c = code(lang)
    s = row.get(c) or row.get("en") or row.get("ko") or key
    return s.format(**kw) if kw else s


def table(prefix, lang=None):
    """All keys under a prefix as {suffix: text}, e.g. table('role.') -> {'Mafia': '마피아', ...}"""
    c = code(lang)
    return {k[len(prefix):]: (v.get(c) or v.get("en") or v.get("ko"))
            for k, v in _load().items() if k.startswith(prefix)}


def prompt_path(base, ext, lang=None):
    """prompts/<base>_<ko|en>.<ext>"""
    return os.path.join(ROOT, "prompts", f"{base}_{code(lang)}.{ext}")


def role(value, lang=None):
    """Mafia/Doctor/Police/Villager or MAFIA/... -> localized role name"""
    v = str(value or "")
    key = {"MAFIA": "Mafia", "DOCTOR": "Doctor", "POLICE": "Police", "VILLAGER": "Villager"}.get(v.upper(), v)
    return t("role." + key, lang) if ("role." + key) in _load() else v
