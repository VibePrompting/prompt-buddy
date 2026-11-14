"""Two requests of 2026-11-12 about the blue suggestions (automatic fixes).

1. The bubble highlights only the change. It used to show the whole replacement in bold, and as
   the model often writes the selected text back unchanged and only adds something at its end
   ("a szöveg ajánló funkció" → "a szöveg ajánló funkció [fájl/modul neve]"), it looked as if it
   were suggesting the user's own text back.
2. Spelling suggestions can be turned off in the settings (the other kinds stay).

Run:
    python tests/test_fix_suggestions.py

Runs without API (fake model answer), with temporary settings.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_fix_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import analyzer  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


# -- 1. highlighting the change -----------------------------------------------------
def test_edit_parts() -> None:
    print("The changing part of the suggestion (edit_parts)")
    p = analyzer.edit_parts("a szöveg ajánló funkció", "a szöveg ajánló funkció [fájl/modul neve]")
    check("append only: the original text is not 'new'",
          p == {"head": "a szöveg ajánló funkció", "old": "", "new": " [fájl/modul neve]", "tail": ""}, str(p))
    p = analyzer.edit_parts("müködik tökéletesen", "működik tökéletesen")
    check("replacing one word: the unchanged continuation separately",
          p == {"head": "", "old": "müködik", "new": "működik", "tail": " tökéletesen"}, str(p))
    p = analyzer.edit_parts("Előfordul gyakran hogy", "Gyakran előfordul, hogy")
    check("reordering: the common end (hogy) stays outside",
          p["tail"] == " hogy" and p["new"] == "Gyakran előfordul," and p["head"] == "", str(p))
    p = analyzer.edit_parts("jobb", "jobb (átláthatóbb, időszakonként)")
    check("a single word + explanation", p["head"] == "jobb" and p["new"] == " (átláthatóbb, időszakonként)", str(p))


def test_bubble() -> None:
    print("The bubble text (offscreen)")
    from PySide6.QtWidgets import QApplication, QWidget
    import app
    qapp = QApplication.instance() or QApplication([])
    host = QWidget()
    b = app.SuggestionBubble(host, lambda: None, lambda: None)
    e = {"op": "replace", "find": "a szöveg ajánló funkció",
         "replace": "a szöveg ajánló funkció [fájl/modul neve]", "category": "konkretsag", "reason": "r"}
    b.show_edit(e, 1, 1, "specificity")
    html = b.text.text()
    check("for an append only the new part is bold", "<b> [fájl/modul neve]</b>" in html
          and "<b>a szöveg" not in html, html)
    check("the original start shortened, faint (…funkció)", "…funkció" in html, html)
    e = {"op": "replace", "find": "müködik tökéletesen", "replace": "működik tökéletesen",
         "category": "helyesiras", "reason": "r"}
    b.show_edit(e, 1, 1, "spelling")
    html = b.text.text()
    check("for a replacement the old one struck through, the new one bold", "<s>müködik</s>" in html and "<b>működik</b>" in html, html)
    check("the unchanged continuation is not bold", "<b>működik tökéletesen</b>" not in html, html)
    e = {"op": "append", "find": "", "replace": "Válaszolj táblázatban.", "category": "formatum", "reason": "r"}
    b.show_edit(e, 1, 1, "format")
    check("append in unchanged form", "+ <b>Válaszolj táblázatban.</b>" in b.text.text(), b.text.text())

    def shown(find: str, replace: str) -> str:
        b.show_edit({"op": "replace", "find": find, "replace": replace, "category": "x", "reason": "r"},
                    1, 1, "x")
        return b.text.text()
    h = shown("a b c", "a c")
    check("deletion: struck through, without an arrow (not 'c instead of b')", "<s>b</s>" in h and "→" not in h, h)
    h = shown("a b", "a")
    check("deletion at the end: a space before the struck word, without an arrow",
          "</span> <s>b</s>" in h and "→" not in h, h)
    h = shown("szkriptet írj", "PowerShell szkriptet írj")
    check("insert before: the new part bold, the original faint after it",
          "<b>PowerShell </b>" in h and "szkriptet…" in h, h)
    h = shown("a  b", "a b")
    check("only whitespace changes: the whole replacement is shown", "<b>a b</b>" in h, h)
    qapp.processEvents()


def test_other_views() -> None:
    print("The same in the card's step bar and the hover tooltip (offscreen)")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextCursor
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    (TMP / "vault").mkdir(exist_ok=True)
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="clean_card",
               vault_log=False, mode="offline", complete_mode="off")
    panel = app.InputPanel(lambda *_a: None, cfg)
    panel.timer.start = lambda *_a: None
    panel.cover(640, 90)
    panel.show()
    text = "Nézd át a szöveg ajánló funkció kódját"
    panel.edit.setPlainText(text)
    c = QTextCursor(panel.edit.document())
    c.setPosition(text.index("a szöveg"))
    c.setPosition(text.index("a szöveg") + len("a szöveg ajánló funkció"), QTextCursor.KeepAnchor)
    panel._edits = [{"op": "replace", "find": "a szöveg ajánló funkció",
                     "replace": "a szöveg ajánló funkció [fájl/modul neve]", "reason": "konkrétabb",
                     "category": "konkretsag", "cur": c}]
    pills: list[str] = []
    panel.guide.show_pill = lambda text, *a, **k: pills.append(text)
    panel._render_fixes()
    panel._render_guide()
    check("the step bar shows only the change", pills and pills[-1] == "…funkció + [fájl/modul neve]",
          repr(pills[-1:]))
    tip = panel._edit_tooltip(text.index("ajánló"))
    check("the hover tooltip too", tip.splitlines()[0] == "…funkció + [fájl/modul neve]", repr(tip))
    panel.close()
    qapp.processEvents()


# -- 2. turning spelling suggestions off --------------------------------------------
def test_spelling_toggle() -> None:
    print("Spelling suggestions on/off")
    sent: list[str] = []
    model_edits = ('{"edits": [{"op": "replace", "find": "müködik", "replace": "működik", '
                   '"category": "helyesiras", "reason": "r"}, {"op": "append", "find": "", '
                   '"replace": "Írd le a lépéseket.", "category": "konkretsag", "reason": "r"}]}')

    def fake(model, system, user, max_tokens, schema=None, effort=None, timeout=None, kind="",
             cached_prefix=""):
        sent.append(cached_prefix + "\n\n" + user)
        return model_edits, "end_turn"

    orig = analyzer._ask_full
    analyzer._ask_full = fake
    try:
        base = {"mode": "api", "analyze_model": "h", "rewrite_model": "s"}
        check("default: on", config.DEFAULTS.get("fix_spelling") is True)
        on = analyzer.autofix("Nem müködik a gomb, nézd meg kérlek", 2, {**base, "fix_spelling": True})
        check("turned on, the spelling suggestion shows",
              [e["category"] for e in on] == ["helyesiras", "konkretsag"], str(on))
        off = analyzer.autofix("Nem müködik a gomb, nézd meg kérlek", 2, {**base, "fix_spelling": False})
        check("turned off, the spelling suggestion is left out, the others stay",
              [e["category"] for e in off] == ["konkretsag"], str(off))
        cats = sent[-1].split("ALLOWED CATEGORIES:")[1].splitlines()[0]
        check("turned off, the model does not even get the category", "helyesiras" not in cats, cats)
        check("turned off, the model is told explicitly not to fix typos either",
              "do not fix typos" in sent[-1].lower(), sent[-1][-200:])
        check("turned on, there is no such ban", "do not fix typos" not in sent[-2].lower())
        lvl1 = analyzer.autofix("Nem müködik a gomb, nézd meg kérlek", 1, {**base, "fix_spelling": False})
        cats = sent[-1].split("ALLOWED CATEGORIES:")[1].splitlines()[0].strip()
        check("on level 1, turned off, only clarity remains", cats == "egyertelmuseg" and lvl1 == [],
              f"{cats!r} {lvl1}")
    finally:
        analyzer._ask_full = orig

    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    cfg = config.load()
    cfg.update({"vault_path": str(TMP / "vault"), "fix_spelling": True})
    dlg = app.SettingsDialog(cfg)
    check("settings have a switch, with the saved value", dlg.spelling.currentData() is True)
    dlg.spelling.setCurrentIndex(dlg.spelling.findData(False))
    dlg._save()
    check("saved into the settings", cfg["fix_spelling"] is False and config.load()["fix_spelling"] is False)
    dlg.close()

    # turning it off also removes the spelling suggestions already highlighted
    panel = app.InputPanel(lambda *_a: None, dict(cfg, mode="offline", complete_mode="off",
                                                  fix_spelling=True, vault_log=False))
    panel._edits = [{"op": "append", "find": "", "replace": "Írd le.", "category": "helyesiras", "reason": "r"},
                    {"op": "append", "find": "", "replace": "Táblázatban.", "category": "formatum", "reason": "r"}]
    app.SettingsDialog.exec = lambda self: self.cfg.__setitem__("fix_spelling", False) or 1
    panel._open_settings()
    check("after closing, the highlighted spelling suggestions disappear, the others stay",
          [e["category"] for e in panel._edits] == ["formatum"], str(panel._edits))
    panel.close()
    qapp.processEvents()


def main() -> int:
    test_edit_parts()
    test_bubble()
    test_other_views()
    test_spelling_toggle()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
