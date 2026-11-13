"""Vault layout: Hungarian or English folder/note names, detected from what exists.

Run:
    python tests/test_vault_layout.py

No API calls; temporary settings and vault folders.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_layout_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import journal  # noqa: E402
import modes  # noqa: E402
import promptlog  # noqa: E402
import saved  # noqa: E402
import vault  # noqa: E402
import weekly  # noqa: E402

journal.LOG_DIR = TMP / "naplo"
FAILS: list[str] = []
HU_ROOT, EN_ROOT = "50 Prompt Buddy", "Prompt Buddy"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def set_ui(lang: str) -> None:
    config.save({**config.load(), "ui_lang": lang})
    vault.clear_layout_cache()


_n = 0


def new_vault(*dirs: str, files: tuple[str, ...] = ()) -> Path:
    global _n
    _n += 1
    p = TMP / f"v{_n}"
    p.mkdir()
    for d in dirs:
        (p / d).mkdir()
    for f in files:
        (p / f).write_text("x", encoding="utf-8")
    return p


def roots(p: Path) -> tuple[bool, bool]:
    return (p / HU_ROOT).is_dir(), (p / EN_ROOT).is_dir()


def test_resolution() -> None:
    print("Resolution")
    set_ui("en")
    p = new_vault()
    vault.ensure(str(p))
    check("empty vault + ui_lang en -> English root created", roots(p) == (False, True), str(roots(p)))
    check("layout says en", vault.layout(str(p)).lang == "en")
    set_ui("hu")
    p = new_vault()
    vault.ensure(str(p))
    check("empty vault + ui_lang hu -> Hungarian root", roots(p) == (True, False), str(roots(p)))
    set_ui("en")
    p = new_vault(HU_ROOT)
    vault.ensure(str(p))
    check("existing Hungarian vault with ui_lang en stays Hungarian",
          roots(p) == (True, False) and vault.layout(str(p)).lang == "hu", str(roots(p)))
    p = new_vault(HU_ROOT, EN_ROOT)
    check("both roots -> Hungarian", vault.layout(str(p)).lang == "hu")
    set_ui("hu")
    p = new_vault(files=(EN_ROOT,))
    vault.ensure(str(p))
    check("a FILE named 'Prompt Buddy' does not count",
          vault.layout(str(p)).lang == "hu" and (p / EN_ROOT).is_file(), str(roots(p)))
    set_ui("en")
    a, b = new_vault(HU_ROOT), new_vault()
    check("two vault paths resolve independently",
          vault.layout(str(a)).lang == "hu" and vault.layout(str(b)).lang == "en")


def test_folders() -> None:
    print("Folders")
    set_ui("en")
    p = new_vault()
    ctx = vault.load_context(str(p), "Proj")
    check("context header is English", ctx.startswith("### Active Claude project"), ctx[:40])
    base = p / EN_ROOT
    check("saved prompts under 'Saved prompts'", saved.folder(str(p)) == base / "Saved prompts", str(saved.folder(str(p))))
    check("weekly under 'Weekly summary'", weekly.week_path(str(p), dt.date(2026, 11, 2)).parent == base / "Weekly summary")
    check("modes under 'Modes'", modes.ensure(str(p)) == base / "Modes")
    s = {"id": "s1", "type": "session", "action": "send", "final_text": "Write a summary of the report",
         "analyses": [], "edits": [], "answers": [], "rewrites": []}
    path = promptlog.append_session(str(p), s, "", "General")
    check("daily log under 'Prompt log'", path is not None and path.parent == base / "Prompt log", str(path))
    check("context and projects under 'Context/Projects'", (base / "Context" / "Projects").is_dir())


def main() -> int:
    test_resolution()
    test_folders()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
