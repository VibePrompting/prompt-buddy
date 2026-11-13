"""A skill-ajánló a panelen: megjelenés, Ctrl+Space / Ctrl+Shift+Space, felület, beállítás.

Futtatás:
    python tests/test_tool_rec_ui.py

API nélkül (hamis elemzővel), ideiglenes beállítás- és vault-mappával, offscreen.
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

TMP = Path(tempfile.mkdtemp(prefix="pb_recui_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
config.save({**config.load(), "ui_lang": "hu"})   # ezek a tesztek a magyar vault-elrendezést feltételezik

import analyzer  # noqa: E402
import journal  # noqa: E402
import tools_catalog  # noqa: E402
from tools_catalog import BOTH, CODE, Tool  # noqa: E402

journal.LOG_DIR = TMP / "naplo"
FAILS: list[str] = []

IDEA = "Szeretnék egy új funkciót tervezni, van egy ötletem"
WORD = "Készíts egy Word dokumentumot a jelentésből"
TOOLS = [Tool("superpowers:brainstorming", "skill", "brainstorming", "Use before creative work", CODE),
         Tool("anthropic-skills:docx", "skill", "docx", "Word documents", BOTH),
         Tool("anthropic-skills:docs", "skill", "docs", "Shareable documents", BOTH)]


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    orig = analyzer.score, analyzer.questions, analyzer.autofix, tools_catalog.cached
    analyzer.score = lambda *a, **k: {"score": 50, "scores": {d: 50 for d in analyzer.DIMS},
                                      "provider": "haiku", "latency_ms": 1}
    analyzer.questions = lambda *a, **k: {"questions": [], "filled": [], "covered": []}
    analyzer.autofix = lambda *a, **k: []
    tools_catalog.cached = lambda *a, **k: TOOLS
    try:
        (TMP / "vault").mkdir(exist_ok=True)
        cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), mode="api", fix_level=2,
                   complete_mode="off", vault_log=False, panel_theme="classic")
        p = app.InputPanel(lambda *_a: None, cfg)
        p.show()

        def key(k, mods=Qt.NoModifier) -> bool:
            return p.eventFilter(p.edit, QKeyEvent(QEvent.KeyPress, k, mods))

        def accept() -> bool:
            return key(Qt.Key_Space, Qt.ControlModifier)

        def dismiss() -> bool:
            return key(Qt.Key_Space, Qt.ControlModifier | Qt.ShiftModifier)

        def fresh() -> None:
            """Új prompt: a szöveg törlése (az elvetett ajánlások listája is ürül)."""
            p.edit.set_ghost("")
            p.edit.setPlainText("")

        def type_text(text: str, target: str = "Claude Code (VS Code)") -> None:
            p._target = target
            p.edit.setPlainText(text)
            p.timer.stop()
            p.deep_timer.stop()
            p._refresh_rec()

        print("Megjelenés")
        check("alapból be van kapcsolva", config.DEFAULTS.get("recommend_tools") is True)
        type_text(IDEA)
        check("Claude Code-ban látszik", p.rec_line.isVisibleTo(p) and "/superpowers:brainstorming" in p.rec_line.text(),
              p.rec_line.text())
        check("magyarázat is van", "Új funkció" in p.rec_line.text() or "Before" in p.rec_line.text(),
              p.rec_line.text())
        check("aktív", p.rec_line.property("active") is True)
        check("a sor a Ctrl+Space-t mutatja", "Ctrl+Space" in p.rec_line.text() and "Tab:" not in p.rec_line.text(),
              p.rec_line.text())
        type_text(IDEA, target="")
        check("ismeretlen felületen nem látszik", not p.rec_line.isVisibleTo(p))

        print("Ctrl+Space")
        type_text(IDEA)
        p._deep_text = IDEA
        check("Ctrl+Space elfogadja", accept())
        check("a szöveg /paranccsal kezdődik", p.edit.toPlainText() == "/superpowers:brainstorming " + IDEA,
              p.edit.toPlainText())
        check("a sor eltűnik", not p.rec_line.isVisibleTo(p))
        check("nem számít érdemi változásnak", not app.substantive_change(p._deep_text, p.edit.toPlainText()),
              p._deep_text)
        p._refresh_rec()
        check("/-rel kezdődő szövegnél nincs újabb ajánlás", not p.rec_line.isVisibleTo(p))

        print("Elsőbbség")
        fresh()
        type_text(IDEA)
        check("az ajánlás látszik (az elsőbbségi próbák előfeltétele)", p._rec is not None)
        p.edit.set_ghost(" és kész")
        p.edit.moveCursor(p.edit.textCursor().MoveOperation.End)
        key(Qt.Key_Tab)
        check("a Tab a ghostot fogadja el, nem az ajánlást", not p.edit.toPlainText().startswith("/")
              and p._rec is not None, p.edit.toPlainText())
        fresh()
        type_text(IDEA)
        check("az ajánlás újra látszik", p._rec is not None)
        accepted = []
        p._edits = [{"category": "konkretsag"}]
        orig_active, p._accept_active = p._accept_active, lambda: accepted.append(1)
        key(Qt.Key_Tab)
        check("a Tab a kék javaslatot fogadja el", accepted == [1] and not p.edit.toPlainText().startswith("/"))
        check("kék javaslat mellett is a Ctrl+Space az ajánlásé", accept() and p.edit.toPlainText().startswith("/"),
              p.edit.toPlainText())
        p._accept_active, p._edits = orig_active, []
        fresh()
        type_text(IDEA)
        check("Shift+Tab nem veti el az ajánlást", not key(Qt.Key_Backtab) and p._rec is not None)

        print("Ctrl+Shift+Space")
        fresh()
        type_text(IDEA)
        check("Ctrl+Shift+Space elveti", dismiss() and not p.rec_line.isVisibleTo(p))
        type_text(IDEA + " még több részlettel")
        check("ugyanannál a promptnál nem jön vissza", not p.rec_line.isVisibleTo(p))
        p.edit.setPlainText("")
        type_text(IDEA)
        check("a szöveg törlése után újra jöhet", p.rec_line.isVisibleTo(p))

        print("claude.ai")
        type_text(WORD, target="claude.ai")
        check("szinkronizált skill ajánlva", p.rec_line.isVisibleTo(p) and "docx" in p.rec_line.text(),
              p.rec_line.text())
        accept()
        check("kérő mondat a prompt nyelvén", p.edit.toPlainText() == "Használd a docx skillt. " + WORD,
              p.edit.toPlainText())

        print("Kódellenőrzés javításai")
        p.edit.setPlainText("")
        type_text(WORD, target="claude.ai")
        accept()
        p._refresh_rec()
        check("claude.ai: elfogadás után nincs láncolt újabb ajánlás", not p.rec_line.isVisibleTo(p),
              p.rec_line.text())
        p.edit.setPlainText("")
        type_text(IDEA)
        check("Claude Code-ban látszik (előfeltétel)", p._rec is not None)
        p.set_target("claude.ai")
        check("felületváltás után nem marad a régi felület ajánlása",
              p._rec is None or p._rec.surface == "claude-ai", repr(p._rec))
        p.edit.setPlainText("")
        p._target = "Claude Code (VS Code)"
        note = Path(cfg["vault_path"]) / "50 Prompt Buddy" / "Skill-ajánló.md"
        good = note.read_bytes()
        note.write_text(note.read_text(encoding="utf-8"), encoding="utf-16")   # nem UTF-8 jegyzet
        scored = []
        orig_score, analyzer.score = analyzer.score, lambda *a, **k: scored.append(1) or orig_score(*a, **k)
        try:
            p.edit.setPlainText(IDEA)
            p.timer.stop()
            p.deep_timer.stop()
            try:
                p._start_analysis()
                crashed = ""
            except Exception as exc:  # noqa: BLE001
                crashed = repr(exc)
            for _ in range(50):
                qapp.processEvents()
                if scored:
                    break
                __import__("time").sleep(0.02)
            check("olvashatatlan jegyzetnél a pontozás akkor is fut", not crashed and scored == [1], crashed)
            check("és nincs ajánlás", not p.rec_line.isVisibleTo(p))
        finally:
            analyzer.score = orig_score
            note.write_bytes(good)

        print("Irányított téma (talking_ghost)")
        g = app.InputPanel(lambda *_a: None, dict(cfg, panel_theme="talking_ghost"))
        g.show()
        check("a téma irányított (előfeltétel)", g._guided)
        g._target = "Claude Code (VS Code)"
        g.edit.setPlainText(IDEA)
        g.timer.stop()
        g.deep_timer.stop()
        g._refresh_rec()
        check("az ajánlás látszik", g._rec is not None)
        check("Ctrl+Space ott is elfogadja", g.eventFilter(g.edit, QKeyEvent(QEvent.KeyPress, Qt.Key_Space,
              Qt.ControlModifier)) and g.edit.toPlainText().startswith("/superpowers:brainstorming "),
              g.edit.toPlainText())
        g.edit.setPlainText("")
        g.edit.setPlainText(IDEA)
        g._refresh_rec()
        check("Ctrl+Shift+Space ott is elveti", g.eventFilter(g.edit, QKeyEvent(QEvent.KeyPress, Qt.Key_Space,
              Qt.ControlModifier | Qt.ShiftModifier)) and g._rec is None)
        g.close()

        print("Offline és kikapcsolás")
        p.edit.setPlainText("")
        p.cfg["mode"] = "offline"
        type_text(IDEA)
        check("offline módban is működik", p.rec_line.isVisibleTo(p))
        p.edit.setPlainText("")
        p.cfg["recommend_tools"] = False
        type_text(IDEA)
        check("kikapcsolva nem látszik", not p.rec_line.isVisibleTo(p))
        p.cfg["recommend_tools"] = True

        dcfg = config.load()
        dcfg.update({"vault_path": str(TMP / "vault"), "recommend_tools": False})
        dlg = app.SettingsDialog(dcfg)
        check("a beállításokban van kapcsoló, a mentett értékkel", dlg.recommend.currentData() is False)
        dlg.recommend.setCurrentIndex(dlg.recommend.findData(True))
        dlg._save()
        check("mentéskor frissül", dlg.cfg["recommend_tools"] is True and config.load()["recommend_tools"] is True)
    finally:
        analyzer.score, analyzer.questions, analyzer.autofix, tools_catalog.cached = orig
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
