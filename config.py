"""Beállítások (%APPDATA%\\PromptBuddy\\config.json) és API-kulcs (Windows hitelesítő-tár)."""

from __future__ import annotations

import json
import os
from pathlib import Path

CFG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "PromptBuddy"
CFG_PATH = CFG_DIR / "config.json"
KEYRING_SERVICE = "PromptBuddy"

DEFAULTS = {
    "vault_path": str(Path.home() / "Documents" / "ObsidianVault"),
    "author": "",                        # a vault-jegyzetek „felelos:” sora (üresen kimarad)
    "mode": "api",                       # "api" | "offline"
    "analyze_model": "claude-haiku-4-5",
    "rewrite_model": "claude-sonnet-5-5",
    "questions_model": "claude-haiku-5-5",  # 2026-11-12 mérés: jobb és kb. 6× olcsóbb a Haiku 4.5-nél
    "pause_ms": 1000,                    # gépelési szünet az elemzés előtt
    "min_chars": 20,
    "fix_level": 2,                      # automatikus javítás: 0 ki … 4 átfogó
    "prompt_mode": "altalanos",          # a modes.py mód-azonosítója
    "vault_log": True,                   # munkamenetek mentése a vault Prompt-napló mappájába
    "questions_open": False,             # a kérdések lenyitható sora alapból csukva
    "score_provider": "haiku",           # pontozás: "haiku" | "jev" | "osszevetes" (Haiku látszik, Jev naplózódik)
    "jev_model": "jev-latest",
    "suggest_bubble": True,              # a kiemelt javaslat felugró buboréka (ki: csak súgó)
    "fix_spelling": True,                # helyesírási javaslatok (ki: csak a többi fajta)
    "recommend_tools": True,             # skill-/agent-/parancsajánló gépelés közben (helyben, API nélkül)
    "recommend_auto_keywords": False,    # új skillhez kulcsszavak a Haiku 5.5-től (induláskor, ~0,001 $/elem)
    "complete_mode": "ai",               # prediktív szöveg: "off" | "local" | "ai" (helyi + AI)
    "complete_model": "claude-haiku-4-5",  # 2026-10-13: a haiku-5-5 rosszul folytatta a félszót
    "ui_lang": "en",                     # a felület nyelve: "en" | "hu" (a tartalom a prompt nyelvét követi)
    "target_modes": {},                  # felület (Target.name) -> az ott utoljára választott mód
    "panel_theme": "dawn_glass",         # a panel témája: a theme.py azonosítói
    "dark_mode": False,                  # a világos témák sötét változata és sötét beállítás-ablak
}

# régebbi beállítás-értékek, amelyeket az új alapértékre cserélünk
_MIGRATE = {"analyze_model": {"claude-haiku-4-5-20251001": "claude-haiku-4-5"},
            "pause_ms": {1500: 1000}}


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CFG_PATH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    for key, table in _MIGRATE.items():
        if cfg.get(key) in table:
            cfg[key] = table[cfg[key]]
    return cfg


def save(cfg: dict) -> None:
    CFG_DIR.mkdir(parents=True, exist_ok=True)
    CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def get_typesafe_key() -> str | None:
    """A TypeSafe (Jev) API-kulcs: Windows hitelesítő-tár, tartalékként TYPESAFE_API_KEY."""
    try:
        import keyring
        key = keyring.get_password(KEYRING_SERVICE, "typesafe")
        if key:
            return key
    except Exception:
        pass
    return os.environ.get("TYPESAFE_API_KEY") or None


def set_typesafe_key(key: str) -> None:
    import keyring
    if key:
        keyring.set_password(KEYRING_SERVICE, "typesafe", key)
    else:
        try:
            keyring.delete_password(KEYRING_SERVICE, "typesafe")
        except Exception:
            pass


def get_api_key() -> str | None:
    try:
        import keyring
        key = keyring.get_password(KEYRING_SERVICE, "anthropic")
        if key:
            return key
    except Exception:
        pass
    return os.environ.get("ANTHROPIC_API_KEY") or None


def set_api_key(key: str) -> None:
    import keyring
    if key:
        keyring.set_password(KEYRING_SERVICE, "anthropic", key)
    else:
        try:
            keyring.delete_password(KEYRING_SERVICE, "anthropic")
        except Exception:
            pass
