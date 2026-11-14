"""Skill suggestions on the panel: display, Ctrl+Space / Ctrl+Shift+Space, surface, setting.

Run:
    python tests/test_tool_rec_ui.py

Without API (fake analyser), with temporary settings and vault folders, offscreen.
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

TMP = Path(tempfile.mkdtemp(prefix="pb_recui_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
config.save({**config.load(), "ui_lang": "hu"})   # these tests assume the Hungarian vault layout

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
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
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
            """New prompt: clearing the text (the list of dismissed suggestions is cleared too)."""
            p.edit.set_ghost("")
            p.edit.setPlainText("")

        def type_text(text: str, target: str = "Claude Code (VS Code)") -> None:
            p._target = target
            p.edit.setPlainText(text)
            p.timer.stop()
            p.deep_timer.stop()
            p._refresh_rec()

        print("Display")
        check("on by default", config.DEFAULTS.get("recommend_tools") is True)
        type_text(IDEA)
        check("visible in Claude Code", p.rec_line.isVisibleTo(p) and "/superpowers:brainstorming" in p.rec_line.text(),
              p.rec_line.text())
        check("has a reason too", "Új funkció" in p.rec_line.text() or "Before" in p.rec_line.text(),
              p.rec_line.text())
        check("active", p.rec_line.property("active") is True)
        check("the line shows Ctrl+Space", "Ctrl+Space" in p.rec_line.text() and "Tab:" not in p.rec_line.text(),
              p.rec_line.text())
        type_text(IDEA, target="")
        check("not visible on an unknown surface", not p.rec_line.isVisibleTo(p))

        print("Ctrl+Space")
        type_text(IDEA)
        p._deep_text = IDEA
        check("Ctrl+Space accepts", accept())
        check("the text starts with /command", p.edit.toPlainText() == "/superpowers:brainstorming " + IDEA,
              p.edit.toPlainText())
        check("the line disappears", not p.rec_line.isVisibleTo(p))
        check("does not count as a substantive change", not app.substantive_change(p._deep_text, p.edit.toPlainText()),
              p._deep_text)
        p._refresh_rec()
        check("no further suggestion for text starting with /", not p.rec_line.isVisibleTo(p))

        print("Priority")
        fresh()
        type_text(IDEA)
        check("the suggestion is visible (precondition of the priority tests)", p._rec is not None)
        p.edit.set_ghost(" és kész")
        p.edit.moveCursor(p.edit.textCursor().MoveOperation.End)
        key(Qt.Key_Tab)
        check("Tab accepts the ghost, not the suggestion", not p.edit.toPlainText().startswith("/")
              and p._rec is not None, p.edit.toPlainText())
        fresh()
        type_text(IDEA)
        check("the suggestion is visible again", p._rec is not None)
        accepted = []
        p._edits = [{"category": "konkretsag"}]
        orig_active, p._accept_active = p._accept_active, lambda: accepted.append(1)
        key(Qt.Key_Tab)
        check("Tab accepts the blue suggestion", accepted == [1] and not p.edit.toPlainText().startswith("/"))
        check("next to a blue suggestion too, Ctrl+Space belongs to the suggestion", accept() and p.edit.toPlainText().startswith("/"),
              p.edit.toPlainText())
        p._accept_active, p._edits = orig_active, []
        fresh()
        type_text(IDEA)
        check("Shift+Tab does not dismiss the suggestion", not key(Qt.Key_Backtab) and p._rec is not None)

        print("Ctrl+Shift+Space")
        fresh()
        type_text(IDEA)
        check("Ctrl+Shift+Space dismisses", dismiss() and not p.rec_line.isVisibleTo(p))
        type_text(IDEA + " még több részlettel")
        check("does not come back for the same prompt", not p.rec_line.isVisibleTo(p))
        p.edit.setPlainText("")
        type_text(IDEA)
        check("may come again after the text is cleared", p.rec_line.isVisibleTo(p))

        print("claude.ai")
        type_text(WORD, target="claude.ai")
        check("synced skill suggested", p.rec_line.isVisibleTo(p) and "docx" in p.rec_line.text(),
              p.rec_line.text())
        accept()
        check("request sentence in the prompt's language", p.edit.toPlainText() == "Használd a docx skillt. " + WORD,
              p.edit.toPlainText())

        print("Code review fixes")
        p.edit.setPlainText("")
        type_text(WORD, target="claude.ai")
        accept()
        p._refresh_rec()
        check("claude.ai: no chained suggestion after accepting", not p.rec_line.isVisibleTo(p),
              p.rec_line.text())
        p.edit.setPlainText("")
        type_text(IDEA)
        check("visible in Claude Code (precondition)", p._rec is not None)
        p.set_target("claude.ai")
        check("after a surface switch the old surface's suggestion does not stay",
              p._rec is None or p._rec.surface == "claude-ai", repr(p._rec))
        p.edit.setPlainText("")
        p._target = "Claude Code (VS Code)"
        note = Path(cfg["vault_path"]) / "50 Prompt Buddy" / "Skill-ajánló.md"
        good = note.read_bytes()
        note.write_text(note.read_text(encoding="utf-8"), encoding="utf-16")   # note that is not UTF-8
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
            check("scoring still runs with an unreadable note", not crashed and scored == [1], crashed)
            check("and there is no suggestion", not p.rec_line.isVisibleTo(p))
        finally:
            analyzer.score = orig_score
            note.write_bytes(good)

        print("Guided theme (talking_ghost)")
        g = app.InputPanel(lambda *_a: None, dict(cfg, panel_theme="talking_ghost"))
        g.show()
        check("the theme is guided (precondition)", g._guided)
        g._target = "Claude Code (VS Code)"
        g.edit.setPlainText(IDEA)
        g.timer.stop()
        g.deep_timer.stop()
        g._refresh_rec()
        check("the suggestion is visible", g._rec is not None)
        check("Ctrl+Space accepts there too", g.eventFilter(g.edit, QKeyEvent(QEvent.KeyPress, Qt.Key_Space,
              Qt.ControlModifier)) and g.edit.toPlainText().startswith("/superpowers:brainstorming "),
              g.edit.toPlainText())
        g.edit.setPlainText("")
        g.edit.setPlainText(IDEA)
        g._refresh_rec()
        check("Ctrl+Shift+Space dismisses there too", g.eventFilter(g.edit, QKeyEvent(QEvent.KeyPress, Qt.Key_Space,
              Qt.ControlModifier | Qt.ShiftModifier)) and g._rec is None)
        g.close()

        print("Offline and turned off")
        p.edit.setPlainText("")
        p.cfg["mode"] = "offline"
        type_text(IDEA)
        check("works in offline mode too", p.rec_line.isVisibleTo(p))
        p.edit.setPlainText("")
        p.cfg["recommend_tools"] = False
        type_text(IDEA)
        check("not visible when turned off", not p.rec_line.isVisibleTo(p))
        p.cfg["recommend_tools"] = True

        dcfg = config.load()
        dcfg.update({"vault_path": str(TMP / "vault"), "recommend_tools": False})
        dlg = app.SettingsDialog(dcfg)
        check("settings have a switch, with the saved value", dlg.recommend.currentData() is False)
        dlg.recommend.setCurrentIndex(dlg.recommend.findData(True))
        dlg._save()
        check("updated on save", dlg.cfg["recommend_tools"] is True and config.load()["recommend_tools"] is True)
    finally:
        analyzer.score, analyzer.questions, analyzer.autofix, tools_catalog.cached = orig
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
