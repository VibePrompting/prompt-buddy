"""Settings (%APPDATA%\\PromptBuddy\\config.json) and API key (Windows credential store)."""

from __future__ import annotations

import json
import os
from pathlib import Path

CFG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "PromptBuddy"
CFG_PATH = CFG_DIR / "config.json"
KEYRING_SERVICE = "PromptBuddy"

DEFAULTS = {
    "vault_path": str(Path.home() / "Documents" / "ObsidianVault"),
    "author": "",                        # the vault notes' "felelos:" (author) line (omitted when empty)
    "mode": "api",                       # "api" | "offline"
    "analyze_model": "claude-haiku-4-5",
    "rewrite_model": "claude-sonnet-5-5",
    "questions_model": "claude-haiku-5-5",  # 2026-11-12 measurement: better and about 6x cheaper than Haiku 4.5
    "pause_ms": 1000,                    # typing pause before the analysis
    "min_chars": 20,
    "fix_level": 2,                      # automatic fixes: 0 off … 4 comprehensive
    "prompt_mode": "altalanos",          # mode id from modes.py
    "vault_log": True,                   # save sessions to the vault's prompt log folder
    "questions_open": False,             # the collapsible questions row starts collapsed
    "score_provider": "haiku",           # scoring: "haiku" | "jev" | "osszevetes" (Haiku is shown, Jev is only logged)
    "jev_model": "jev-latest",
    "suggest_bubble": True,              # pop-up bubble for the active suggestion (off: tooltip only)
    "fix_spelling": True,                # spelling suggestions (off: only the other kinds)
    "recommend_tools": True,             # skill / agent / command suggestions while typing (local, no API)
    "recommend_auto_keywords": False,    # keywords for new skills from Haiku 5.5 (at startup, ~$0.001 per item)
    "complete_mode": "ai",               # predictive text: "off" | "local" | "ai" (local + AI)
    "complete_model": "claude-haiku-4-5",  # 2026-10-13: haiku-5-5 continued half-typed words badly
    "ui_lang": "en",                     # interface language: "en" | "hu" (content follows the prompt's language)
    "target_modes": {},                  # surface (Target.name) -> the mode last chosen there
    "panel_theme": "dawn_glass",         # panel theme: ids from theme.py
    "dark_mode": False,                  # dark variant of the light themes and a dark settings window
}

# older setting values that are replaced with the new default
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
    """The TypeSafe (Jev) API key: Windows credential store, falling back to TYPESAFE_API_KEY."""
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
