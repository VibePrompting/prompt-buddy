"""A kék javaslatok (automatikus javítás) két 2026-11-12-i kérése.

1. A buborék csak a változást emelje ki. Eddig a teljes cserét mutatta félkövéren, és mivel a
   modell gyakran a kijelölt szöveget változatlanul visszaírja, csak a végére tesz valamit
   ("a szöveg ajánló funkció" → "a szöveg ajánló funkció [fájl/modul neve]"), úgy látszott,
   mintha a felhasználó saját szövegét ajánlaná vissza.
2. A helyesírási javaslatok kikapcsolhatók a beállításokban (a többi fajta marad).

Futtatás:
    python tests/test_fix_suggestions.py

API nélkül fut (hamis modellválasszal), ideiglenes beállításokkal.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


# -- 1. a változás kiemelése ----------------------------------------------------------
def test_edit_parts() -> None:
    print("A javaslat változó része (edit_parts)")
    p = analyzer.edit_parts("a szöveg ajánló funkció", "a szöveg ajánló funkció [fájl/modul neve]")
    check("csak hozzáírás: az eredeti szöveg nem 'új'",
          p == {"head": "a szöveg ajánló funkció", "old": "", "new": " [fájl/modul neve]", "tail": ""}, str(p))
    p = analyzer.edit_parts("müködik tökéletesen", "működik tökéletesen")
    check("egy szó cseréje: a változatlan folytatás külön",
          p == {"head": "", "old": "müködik", "new": "működik", "tail": " tökéletesen"}, str(p))
    p = analyzer.edit_parts("Előfordul gyakran hogy", "Gyakran előfordul, hogy")
    check("átrendezés: a közös vég (hogy) kívül marad",
          p["tail"] == " hogy" and p["new"] == "Gyakran előfordul," and p["head"] == "", str(p))
    p = analyzer.edit_parts("jobb", "jobb (átláthatóbb, időszakonként)")
    check("egyetlen szó + magyarázat", p["head"] == "jobb" and p["new"] == " (átláthatóbb, időszakonként)", str(p))


def test_bubble() -> None:
    print("A buborék szövege (offscreen)")
    from PySide6.QtWidgets import QApplication, QWidget
    import app
    qapp = QApplication.instance() or QApplication([])
    host = QWidget()
    b = app.SuggestionBubble(host, lambda: None, lambda: None)
    e = {"op": "replace", "find": "a szöveg ajánló funkció",
         "replace": "a szöveg ajánló funkció [fájl/modul neve]", "category": "konkretsag", "reason": "r"}
    b.show_edit(e, 1, 1, "specificity")
    html = b.text.text()
    check("hozzáírásnál csak az új rész félkövér", "<b> [fájl/modul neve]</b>" in html
          and "<b>a szöveg" not in html, html)
    check("az eredeti eleje rövidítve, halványan (…funkció)", "…funkció" in html, html)
    e = {"op": "replace", "find": "müködik tökéletesen", "replace": "működik tökéletesen",
         "category": "helyesiras", "reason": "r"}
    b.show_edit(e, 1, 1, "spelling")
    html = b.text.text()
    check("cserénél a régi áthúzva, az új félkövér", "<s>müködik</s>" in html and "<b>működik</b>" in html, html)
    check("a változatlan folytatás nem félkövér", "<b>működik tökéletesen</b>" not in html, html)
    e = {"op": "append", "find": "", "replace": "Válaszolj táblázatban.", "category": "formatum", "reason": "r"}
    b.show_edit(e, 1, 1, "format")
    check("hozzáfűzés változatlan formában", "+ <b>Válaszolj táblázatban.</b>" in b.text.text(), b.text.text())

    def shown(find: str, replace: str) -> str:
        b.show_edit({"op": "replace", "find": find, "replace": replace, "category": "x", "reason": "r"},
                    1, 1, "x")
        return b.text.text()
    h = shown("a b c", "a c")
    check("törlés: áthúzva, nyíl nélkül (nem 'b helyett c')", "<s>b</s>" in h and "→" not in h, h)
    h = shown("a b", "a")
    check("törlés a végén: szóköz az áthúzott szó előtt, nyíl nélkül",
          "</span> <s>b</s>" in h and "→" not in h, h)
    h = shown("szkriptet írj", "PowerShell szkriptet írj")
    check("elé írás: az új rész félkövér, az eredeti halványan utána",
          "<b>PowerShell </b>" in h and "szkriptet…" in h, h)
    h = shown("a  b", "a b")
    check("csak szóköz változik: a teljes csere látszik", "<b>a b</b>" in h, h)
    qapp.processEvents()


def test_other_views() -> None:
    print("Ugyanez a kártya lépés-sávjában és az egér alatti súgóban (offscreen)")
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
    check("a lépés-sáv csak a változást mutatja", pills and pills[-1] == "…funkció + [fájl/modul neve]",
          repr(pills[-1:]))
    tip = panel._edit_tooltip(text.index("ajánló"))
    check("az egér alatti súgó is", tip.splitlines()[0] == "…funkció + [fájl/modul neve]", repr(tip))
    panel.close()
    qapp.processEvents()


# -- 2. a helyesírási javaslatok kikapcsolása ---------------------------------------
def test_spelling_toggle() -> None:
    print("Helyesírási javaslatok be/ki")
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
        check("alapértelmezés: be", config.DEFAULTS.get("fix_spelling") is True)
        on = analyzer.autofix("Nem müködik a gomb, nézd meg kérlek", 2, {**base, "fix_spelling": True})
        check("bekapcsolva a helyesírási javaslat megjelenik",
              [e["category"] for e in on] == ["helyesiras", "konkretsag"], str(on))
        off = analyzer.autofix("Nem müködik a gomb, nézd meg kérlek", 2, {**base, "fix_spelling": False})
        check("kikapcsolva a helyesírási javaslat kimarad, a többi marad",
              [e["category"] for e in off] == ["konkretsag"], str(off))
        cats = sent[-1].split("MEGENGEDETT KATEGÓRIÁK:")[1].splitlines()[0]
        check("kikapcsolva a modell meg sem kapja a kategóriát", "helyesiras" not in cats, cats)
        check("kikapcsolva a modell kifejezetten tudja, hogy elírást se javítson",
              "elírást ne javíts" in sent[-1].lower(), sent[-1][-200:])
        check("bekapcsolva nincs ilyen tiltás", "elírást ne javíts" not in sent[-2].lower())
        lvl1 = analyzer.autofix("Nem müködik a gomb, nézd meg kérlek", 1, {**base, "fix_spelling": False})
        cats = sent[-1].split("MEGENGEDETT KATEGÓRIÁK:")[1].splitlines()[0].strip()
        check("1. szinten kikapcsolva csak az egyértelműség marad", cats == "egyertelmuseg" and lvl1 == [],
              f"{cats!r} {lvl1}")
    finally:
        analyzer._ask_full = orig

    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    cfg = config.load()
    cfg.update({"vault_path": str(TMP / "vault"), "fix_spelling": True})
    dlg = app.SettingsDialog(cfg)
    check("a beállításokban van kapcsoló, a mentett értékkel", dlg.spelling.currentData() is True)
    dlg.spelling.setCurrentIndex(dlg.spelling.findData(False))
    dlg._save()
    check("mentéskor a beállításba kerül", cfg["fix_spelling"] is False and config.load()["fix_spelling"] is False)
    dlg.close()

    # a kikapcsolás a már kiemelt helyesírási javaslatokat is eltünteti
    panel = app.InputPanel(lambda *_a: None, dict(cfg, mode="offline", complete_mode="off",
                                                  fix_spelling=True, vault_log=False))
    panel._edits = [{"op": "append", "find": "", "replace": "Írd le.", "category": "helyesiras", "reason": "r"},
                    {"op": "append", "find": "", "replace": "Táblázatban.", "category": "formatum", "reason": "r"}]
    app.SettingsDialog.exec = lambda self: self.cfg.__setitem__("fix_spelling", False) or 1
    panel._open_settings()
    check("bezárás után a kiemelt helyesírási javaslatok eltűnnek, a többi marad",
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
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
