"""The guided card (Clean card, Dawn frame, Talking ghost): steps and keys.

Run:
    python tests/test_guided_card.py [screenshot folder]

No API calls (offline mode); the panel is built without a screen (offscreen) with a temporary
vault and settings file. If you give a folder, a picture of every step of every card is saved there.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_guided_"))
config.CFG_DIR = TMP / "cfg"                     # the real config.json is left untouched
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import guide  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import theme  # noqa: E402

journal.LOG_DIR = TMP / "log"                    # the real log is left untouched
FAILS: list[str] = []
GUIDED = ("clean_card", "dawn_frame", "talking_ghost")
TEXT = "Javítsd ki a hibát a parserben"
SCORES = {"score": 41, "scores": {"cel": 72, "kontextus": 40, "szerkezet": 65, "konkretsag": 38}}
BEST = {"score": 87, "scores": {"cel": 88, "kontextus": 86, "szerkezet": 84, "konkretsag": 90}}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_next_step() -> None:
    print("Order of the steps")
    args = dict(has_text=True, ghost=True, edits=True, question=True, busy=True, score=90)
    check("empty text: no step", guide.next_step(**{**args, "has_text": False}) == guide.IDLE)
    check("finishing the sentence first", guide.next_step(**args) == guide.GHOST)
    args["ghost"] = False
    check("then the refinement", guide.next_step(**args) == guide.FIX)
    args["edits"] = False
    check("then the question", guide.next_step(**args) == guide.QUESTION)
    args["question"] = False
    check("no call to send while analysing", guide.next_step(**args) == guide.BUSY)
    args["busy"] = False
    check("ready to send at a good score", guide.next_step(**args) == guide.READY)
    check("only send at a weak score", guide.next_step(**{**args, "score": 40}) == guide.SEND)
    check("no call to send without a score", guide.next_step(**{**args, "score": None}) == guide.IDLE)


def press(panel, key, mods=Qt.NoModifier) -> bool:
    """Through the text box's event filter, as if the key were pressed; True if the panel handled it."""
    return panel.eventFilter(panel.edit, QKeyEvent(QEvent.KeyPress, key, mods))


def question(multi: bool = False) -> dict:
    return {"id": "q", "question": "Mi maradjon változatlan?", "why": "",
            "options": ["Publikus API", "Kimeneti formátum"], "multi": multi,
            "sel": [], "own": "", "mindegy": False}


def fix() -> dict:
    return {"op": "append", "find": "", "replace": "Írj tesztet is.", "reason": "ellenőrizhető",
            "category": "ellenorzes"}


def settle(app) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        app.processEvents()
        if not any(w.isRunning() for w in fix_workers):
            break
    app.processEvents()


fix_workers: list = []


def test_flow(app, pb, shots: Path | None) -> None:
    for theme_id in GUIDED:
        print(f"{theme_id}: the full round")
        (TMP / "vault").mkdir(exist_ok=True)
        cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme=theme_id,
                   vault_log=False, mode="offline", complete_mode="off")
        sent: list[tuple[str, bool]] = []
        panel = pb.InputPanel(lambda text, send: sent.append((text, send)), cfg)
        panel.timer.setInterval(10 ** 6)         # the test supplies the analysis, not the offline thread
        panel.timer.start = lambda *_a: None
        panel.cover(640, 90)
        panel.show()
        panel.edit.setFocus()
        view = panel.score_view
        view._anim.setDuration(1)

        def shot(name: str) -> None:
            if view._target is not None:     # show the count-up animation's final state
                view._anim.stop()
                view._step(1.0)
            panel._do_relayout()
            app.processEvents()
            if shots:
                panel.grab().save(str(shots / f"{theme_id}-{name}.png"))

        check("the guided layout is active", panel._guided and panel.head.isVisibleTo(panel)
              and panel.bottom.isHidden())
        shot("1-ures")
        check("when empty, Tab keeps its usual role", not press(panel, Qt.Key_Tab))

        panel.edit.setPlainText(TEXT)
        cur = panel.edit.textCursor()
        cur.movePosition(QTextCursor.End)
        panel.edit.setTextCursor(cur)
        panel._render_scores(SCORES)
        panel._scores = SCORES
        settle(app)
        view._anim.stop()
        view._step(1.0)
        check("the score shows in the header", panel.score_chip.number.text() == "41")
        check("the bars start collapsed", view.isHidden())
        panel._toggle_score()
        check("a click expands them", not view.isHidden())
        shot("2-savok")
        panel._toggle_score()

        panel.edit.set_ghost(" és gyorsítsd fel.")
        panel._ghost_base = panel.edit.toPlainText()
        panel._render_guide()
        check("ghost: finishing the sentence is the step", panel._current_step() == guide.GHOST)
        shot("3-ghost")
        check("Ctrl+→ accepts one word", press(panel, Qt.Key_Right, Qt.ControlModifier)
              and panel.edit.toPlainText() == TEXT + " és")
        panel.edit.set_ghost(" gyorsítsd fel.")
        panel._ghost_base = panel.edit.toPlainText()
        panel._last_tab = 0.0
        check("one Tab the next word", press(panel, Qt.Key_Tab)
              and panel.edit.toPlainText() == TEXT + " és gyorsítsd")
        panel.edit.set_ghost(" fel.")            # the test turned off re-prediction, so do it by hand
        panel._ghost_base = panel.edit.toPlainText()
        check("a quick second Tab the whole", press(panel, Qt.Key_Tab)
              and panel.edit.toPlainText() == TEXT + " és gyorsítsd fel.")
        panel.edit.set_ghost(" még valami")
        panel._ghost_base = panel.edit.toPlainText()
        check("Shift+Tab removes the ghost", press(panel, Qt.Key_Backtab) and not panel.edit.ghost())

        doc_text = panel.edit.toPlainText()
        c = QTextCursor(panel.edit.document())
        c.setPosition(doc_text.index("a hibát"))
        c.setPosition(doc_text.index("a hibát") + len("a hibát a parserben"), QTextCursor.KeepAnchor)
        panel._edits = [{"op": "replace", "find": "a hibát a parserben",
                         "replace": "a null-ellenőrzést a parser.py fájlban", "reason": "konkrétabb",
                         "category": "konkretsag", "cur": c}, fix(), {**fix(), "replace": "Elvetendő."}]
        panel._render_fixes()
        panel._render_guide()
        check("refinement: the step bar shows it, not the old bubble",
              panel._current_step() == guide.FIX and panel.tip.isHidden())
        shot("4-javitas")
        panel._last_tab = time.monotonic()       # the ghost has just been used up with a Tab
        check("the second of a double Tab does not accept the fix", press(panel, Qt.Key_Tab)
              and len(panel._edits) == 3)
        check("Tab accepts it", press(panel, Qt.Key_Tab) and "null-ellenőrzést" in panel.edit.toPlainText())
        press(panel, Qt.Key_Tab)
        check("the append goes in too", "Írj tesztet is." in panel.edit.toPlainText())
        press(panel, Qt.Key_Backtab)
        check("Shift+Tab rejects it", "Elvetendő." not in panel.edit.toPlainText() and not panel._edits)

        panel._qs = [question(), question(multi=True) | {"question": "Melyik fájlok?"},
                     question() | {"question": "Átugrandó?"}, question() | {"question": "Saját?"}]
        panel._show_questions()
        panel._render_guide()
        check("question: only one at a time", panel._current_step() == guide.QUESTION
              and panel.guide.question.text() == "Mi maradjon változatlan?")
        check("the old question list stays hidden", panel.questions.isHidden() and panel.q_toggle.isHidden())
        shot("5-kerdes")
        before = panel.edit.toPlainText()
        check("Alt+1 answers", press(panel, Qt.Key_1, Qt.AltModifier)
              and panel._qs[0]["sel"] == ["Publikus API"])
        check("the next question comes right away", panel._current_question() is panel._qs[1])
        fix_workers[:] = list(panel._workers)
        settle(app)
        app.processEvents()
        after = panel.edit.toPlainText()
        check("the answer goes to the end of the prompt", after.startswith(before) and "Publikus API" in after, after[-60:])

        panel._guide_pick(0)
        panel._guide_pick(1)
        panel._render_guide()
        check("multiple choice: not an answer before Done", panel._current_question() is panel._qs[1]
              and panel._draft == panel._qs[1]["options"])
        panel._guide_pick(1)
        check("clicking again removes it", panel._draft == ["Publikus API"])
        panel._guide_finish()
        check("Done records it", panel._qs[1]["sel"] == ["Publikus API"])
        press(panel, Qt.Key_Backtab)
        check("Shift+Tab skips it (mindegy)", panel._qs[2]["mindegy"]
              and panel._current_question() is panel._qs[3])
        panel._guide_typed("Csak a parser")
        check("an own answer is an answer too", panel._qs[3]["own"] == "Csak a parser")
        fix_workers[:] = list(panel._workers)
        settle(app)
        check("the own answer goes in too", "Csak a parser" in panel.edit.toPlainText())

        panel._scores = BEST
        panel._busy = False
        panel._render_scores(BEST)
        panel._render_guide()
        check("all done: calls to send", panel._current_step() == guide.READY)
        shot("6-kesz")
        check("in the done state Tab does not send", press(panel, Qt.Key_Tab) and not sent)
        check("Ctrl+Enter sends", press(panel, Qt.Key_Return, Qt.ControlModifier) and sent and sent[-1][1])
        panel.on_delivered(True, "")
        check("a clean sheet after sending", not panel.edit.toPlainText() and not panel._qs
              and panel.score_chip.number.text() == "–")

        panel.edit.setEnabled(True)
        panel.edit.setPlainText(TEXT)
        panel._guide_key = None
        panel._qs = [question()]
        panel._guide_pick(0)
        press(panel, Qt.Key_Escape)
        check("Esc hands it over, including the answer still running", not sent[-1][1] and "Publikus API" in sent[-1][0])
        panel._answer_jobs.clear()
        panel.on_delivered(True, "")
        panel.show()

        menu = panel._build_more_menu()
        labels = [a.text() for a in menu.actions()]
        for key in ("rewrite", "save", "g_saved", "g_level", "settings"):
            check(f"in the ⋯ menu: {i18n.t(key)}", i18n.t(key) in labels)
        panel._show_tab(1)
        panel._render_guide()
        check("Saved prompts: there is a way back, the step bar is hidden", panel.back_btn.isVisibleTo(panel)
              and not panel.guide.pill.isVisibleTo(panel))
        shot("7-mentett")
        panel._show_tab(0)

        for w in list(panel._workers):
            w.wait(2000)
        panel.close()


def test_switch(app, pb) -> None:
    print("Switching themes live")
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="classic", vault_log=False,
               mode="offline", complete_mode="off")
    panel = pb.InputPanel(lambda *_a: None, cfg)
    panel.cover(640, 90)
    panel.show()
    panel._do_relayout()
    old_h = panel.height()
    check("the old theme keeps the button row", not panel._guided and panel.bottom.isVisibleTo(panel))
    check("in the old theme the mode is in the button row", panel.mode_combo.parent() is panel.help_actions)
    panel.edit.setPlainText(TEXT)
    panel._scores = SCORES
    panel._qs = [question()]
    panel.edit.set_ghost(" és még")
    for theme_id in GUIDED:
        panel.apply_theme(theme_id)
        panel._do_relayout()
        panel.grab()
        check(f"{theme_id}: the mode goes into the header", panel.mode_combo.parent() is panel.head)
        check(f"{theme_id}: the card's bottom is in place", panel.card.geometry().bottom() ==
              panel.height() - pb.PANEL_PAD - 1, str(panel.card.geometry()))
        speech = theme.current()["guided"]["speech"]
        check(f"{theme_id}: the step is in place", (panel.guide.parent() is panel.speech) == speech)
        check(f"{theme_id}: no ghost inside the card (the ghost window sits on it)",
              not panel.perch.isVisibleTo(panel) and not panel.head_mark.isVisibleTo(panel))
        top_left = panel.card.mapToGlobal(pb.QPoint(0, 0))
        anchor = panel.card_anchor()
        check(f"{theme_id}: the ghost's anchor is the card's top edge, 16 px in",
              anchor[2] == top_left.y() and anchor[0] + 10 == top_left.x() + 16, str(anchor))
        if speech:
            check("the speech bubble keeps its room above the card", panel.card.y() >= pb.PERCH_TOP - 1,
                  str(panel.card.y()))
    panel.apply_theme("classic")
    panel._do_relayout()
    check("back to the button row", not panel._guided and panel.bottom.isVisibleTo(panel)
          and panel.mode_combo.parent() is panel.help_actions and panel.guide.isHidden())
    check("the questions are back on the old row", panel.q_toggle.isVisibleTo(panel))
    panel.edit.clear()
    panel._reset_suggestions()
    panel.edit.set_ghost("")
    for _ in range(10):                  # Qt gives the size of hidden items in the next round
        app.processEvents()
    panel._do_relayout()
    check("the old theme's height did not change", panel.height() == old_h, f"{panel.height()} vs {old_h}")
    panel.close()


def test_dark(app, pb, shots: Path | None) -> None:
    print("Dark mode")
    for theme_id, dark in theme.DARK.items():
        check(f"{theme_id}: every token present", set(dark) == set(theme.THEMES["classic"]),
              str(set(dark) ^ set(theme.THEMES["classic"])))
        if dark["guided"]:
            check(f"{theme_id}: the guided tokens too",
                  set(dark["guided"]) == set(theme.THEMES["clean_card"]["guided"]))
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="clean_card", vault_log=False,
               mode="offline", complete_mode="off")
    panel = pb.InputPanel(lambda *_a: None, cfg)
    panel.timer.start = lambda *_a: None
    panel.cover(640, 90)
    panel.show()
    check("light by default", not theme.is_dark() and theme.current() is theme.THEMES["clean_card"])
    seen: list[int] = []
    panel.theme_changed.connect(lambda: seen.append(1))

    dialog = pb.SettingsDialog(cfg, panel.apply_theme, panel.apply_dark)
    check("in light mode the settings window keeps the system look", dialog.styleSheet() == "")
    dialog.dark.setCurrentIndex(1)
    check("the switch takes effect immediately", theme.is_dark() and theme.current() is theme.DARK["clean_card"])
    check("the panel, the orb and the tray are notified too", len(seen) == 1)
    check("the settings window is dark too", theme.current()["popup_bg"] in dialog.styleSheet())
    check("without saving the setting does not change", cfg["dark_mode"] is False)
    if shots:
        dialog.setFixedWidth(560)
        dialog.grab().save(str(shots / "dark-beallitasok.png"))
    panel.score_view._anim.setDuration(1)
    panel.edit.setPlainText(TEXT)
    panel.edit.moveCursor(QTextCursor.End)
    panel._scores = SCORES
    panel._render_scores(SCORES)

    for theme_id in GUIDED:
        panel.apply_theme(theme_id)
        check(f"{theme_id}: dark variant is active", theme.current() is theme.DARK[theme_id])
        for name, setup in (("ghost", lambda: panel.edit.set_ghost(" és gyorsítsd fel.")),
                            ("kerdes", lambda: (panel.edit.set_ghost(""), panel._qs.append(question()))),
                            ("kesz", lambda: panel._qs.clear())):
            setup()
            panel._scores = BEST if name == "kesz" else SCORES
            panel._render_scores(panel._scores)
            panel._busy = False
            panel._render_guide()
            panel.score_view._anim.stop()
            panel.score_view._step(1.0)
            for _ in range(5):
                app.processEvents()
            panel._do_relayout()
            if shots:
                panel.grab().save(str(shots / f"dark-{theme_id}-{name}.png"))
        panel.edit.set_ghost("")
        panel._scores = SCORES
    for theme_id in ("dawn_glass", "dawn_accent", "classic"):
        panel.apply_theme(theme_id)
        check(f"{theme_id}: an already dark theme does not change", theme.current() is theme.THEMES[theme_id])
    panel.apply_theme("butter_paper")
    check("Butter paper has a dark variant too", theme.current() is theme.DARK["butter_paper"])
    panel.grab()
    pb.Toast().apply_theme()
    menu = panel._build_more_menu()
    menu.deleteLater()
    panel.apply_theme("clean_card")
    panel.apply_dark(False)
    check("switched back, the light one is the old one", theme.current() is theme.THEMES["clean_card"])
    panel._score_open = False
    panel.close()


def main() -> None:
    i18n.set_language("hu")
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    import app as pb
    test_next_step()
    test_flow(app, pb, shots)
    test_switch(app, pb)
    test_dark(app, pb, shots)
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
