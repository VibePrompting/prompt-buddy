"""Next-prompt suggestions in the panel, the dot on the ghost and the Controller's flow.

Run:
    python tests/test_next_prompt_ui.py

No API calls: every model call (analyzer._ask_full) is replaced by a fake that records its kind and
fails; the suggestion call (nextprompt.run) is replaced by a fake that returns fixed items. The
panel is built without a screen (offscreen) with a temporary vault, settings and journal.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_nextprompt_ui_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import analyzer  # noqa: E402
import completer  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import nextprompt  # noqa: E402

journal.LOG_DIR = TMP / "log"
FAILS: list[str] = []
CALLS: list[str] = []          # kinds of the model calls that were started
ITEMS = [{"text": "Make the zip file from the Speedtest Tools folder"},
         {"text": "Check whether Outlook blocks the .ps1 attachments"},
         {"text": "Write a short e-mail to go with the attachment"}]


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def fake_ask_full(model, system, user, max_tokens, schema=None, effort=None, timeout=None,
                  kind="other", cached_prefix=""):
    CALLS.append(kind)
    raise analyzer.AnalysisError("no API in tests")


analyzer._ask_full = fake_ask_full


def wait(app, ms: int, until=None) -> None:
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        if until is not None and until():
            return
        time.sleep(0.01)


def key(widget, k, mods=Qt.NoModifier) -> None:
    QApplication.sendEvent(widget, QKeyEvent(QEvent.KeyPress, k, mods))


def new_cfg(**kw) -> dict:
    (TMP / "vault").mkdir(exist_ok=True)
    return {**config.DEFAULTS, "vault_path": str(TMP / "vault"), "vault_log": False, "mode": "api",
            "complete_mode": "ai", "pause_ms": 50, "min_chars": 10, "panel_theme": "classic", **kw}


def new_panel(pb, **kw):
    panel = pb.InputPanel(lambda *_a: None, new_cfg(**kw))
    panel.cover(640, 90)
    panel.show()
    panel.set_target("Claude desktop")
    return panel


def test_panel(app, pb) -> None:
    print("In the panel")
    panel = new_panel(pb)
    panel.set_suggestions(ITEMS)
    check("shown in an empty editor", panel.suggestions_shown())
    check("the hint line is there", i18n.t("sugg_hint") in panel.sugg_box.findChild(pb.QLabel, "sugg_hint").text())
    row = panel.sugg_rows[0].text()
    check("a row shows the suggestion without a score", ITEMS[0]["text"] in row and "<i>" not in row, row)

    panel.edit.setPlainText("my own draft")
    check("not shown over a draft", not panel.suggestions_shown())
    check("the draft is kept", panel.edit.toPlainText() == "my own draft")
    panel.edit.clear()
    check("shown again when the editor is empty", panel.suggestions_shown())

    # the guided themes are the default ones: the empty editor has no step there, Tab and Alt are free
    for th in ("clean_card", "talking_ghost"):
        guided = new_panel(pb, panel_theme=th)
        guided.set_suggestions(ITEMS)
        wait(app, 50)
        check(f"shown in a guided theme ({th})", guided._guided and guided.suggestions_shown()
              and guided.sugg_box.isVisible())
        guided.edit.setFocus()
        CALLS.clear()
        key(guided.edit, Qt.Key_Tab)
        check(f"Tab accepts the first in a guided theme ({th})",
              guided.edit.toPlainText() == ITEMS[0]["text"], guided.edit.toPlainText())
        wait(app, 800)
        check(f"no call after accepting in a guided theme ({th})", CALLS == [], str(CALLS))
    guided = new_panel(pb, panel_theme="talking_ghost")
    guided.set_suggestions(ITEMS)
    guided.edit.setFocus()
    key(guided.edit, Qt.Key_2, Qt.AltModifier)
    check("Alt+2 accepts the second in a guided theme", guided.edit.toPlainText() == ITEMS[1]["text"],
          guided.edit.toPlainText())

    panel.set_target("chatgpt.com")
    check("another surface: the old suggestions go", not panel.suggestions_shown())


def test_accept(app, pb) -> None:
    print("Accepting")
    panel = new_panel(pb)
    panel.set_suggestions(ITEMS)
    panel.edit.setFocus()
    CALLS.clear()
    key(panel.edit, Qt.Key_Tab)
    check("Tab accepts the first", panel.edit.toPlainText() == ITEMS[0]["text"], panel.edit.toPlainText())
    check("no score after accepting (it comes when the user types)", panel._scores is None,
          str(panel._scores))
    check("the list is gone after accepting", not panel.suggestions_shown())
    check("no timer is running", not (panel.timer.isActive() or panel.deep_timer.isActive()
                                      or panel.ctimer.isActive()))
    wait(app, 800)
    check("no call after accepting (no prediction, scoring, questions, fixes)", CALLS == [], str(CALLS))
    s = panel._session
    check("the session remembers the suggestion, unedited",
          s is not None and s.get("suggestion") == {"text": ITEMS[0]["text"], "edited": False}, str(s))

    panel.edit.moveCursor(panel.edit.textCursor().MoveOperation.End)
    panel.edit.insertPlainText(" now")
    check("a hand keystroke brings the analysis back", panel.timer.isActive())
    check("the suggestion counts as edited", panel._session["suggestion"]["edited"] is True)
    wait(app, 800, until=lambda: "score" in CALLS)
    check("the scoring call starts after typing", "score" in CALLS, str(CALLS))

    panel = new_panel(pb)
    panel.set_suggestions(ITEMS)
    panel.edit.setFocus()
    key(panel.edit, Qt.Key_2, Qt.AltModifier)
    check("Alt+2 accepts the second", panel.edit.toPlainText() == ITEMS[1]["text"], panel.edit.toPlainText())
    panel.edit.clear()
    panel.set_suggestions(ITEMS[:1])
    key(panel.edit, Qt.Key_3, Qt.AltModifier)
    check("Alt+3 with one suggestion does nothing", panel.edit.toPlainText() == "")


def test_bubble(app, pb) -> None:
    print("The dot on the ghost")
    b = pb.Bubble(lambda: None)
    b.set_suggest(True)
    check("dot on: its tooltip", b.toolTip() == i18n.t("bubble_suggest"), b.toolTip())
    b.set_suggest(False)
    check("dot off: the plain tooltip", b.toolTip() == "Prompt Buddy")


def test_ghost_anchor(app, pb) -> None:
    print("The ghost on the input box and on the card")
    import tracker
    ctrl = pb.Controller(tracker.ClaudeTracker(os.getpid()), new_cfg(edge_glow=False))
    real = pb.project_input
    pb.project_input = lambda st, win: (100, 600, 700, 660)
    try:
        ctrl.state = tracker.State(visible=True)
        ctrl.apply()
        check("closed: the ghost sits on the input box", ctrl.bubble._open is False
              and ctrl.bubble._anchor == (100, 700, 600), str(ctrl.bubble._anchor))
        ctrl.toggle_panel()
        wait(app, 100)
        check("open: on the card", ctrl.bubble._open is True
              and ctrl.bubble._anchor == ctrl.panel.card_anchor(),
              f"{ctrl.bubble._anchor} {ctrl.panel.card_anchor()}")
        check("the ghost is above the panel", ctrl.bubble.isVisible())
        ctrl.panel.score_value.emit(20)
        check("a weak score turns the ghost red", ctrl.bubble._state == "low")
        ctrl.panel.thinking.emit(True)
        check("scoring: the ghost thinks", ctrl.bubble._brain.thinking)
        ctrl.panel.thinking.emit(False)
        ctrl.panel.score_value.emit(85)
        ctrl.bubble._brain.action = None
        ctrl.panel.sent.emit("a strong prompt")
        check("sent with a green score: flip", ctrl.bubble._brain.action == "flip")
        ctrl.panel._reset_suggestions()      # what sending / emptying the box does
        check("a cleared score: the ghost's own colour again", ctrl.bubble._score == -1
              and ctrl.bubble._state == "own", f"{ctrl.bubble._score} {ctrl.bubble._state}")
        ctrl.on_delivered(True, "")
        ctrl.panel.hide()                    # what the panel itself does after a delivery
        wait(app, 100)
        check("ghost_returns_after_delivery", ctrl.bubble._open is False
              and ctrl.bubble._anchor == (100, 700, 600), str(ctrl.bubble._anchor))
        ctrl.toggle_panel()
        wait(app, 100)
        ctrl.bubble._brain.action = None
        ctrl.panel.edit.clear()
        fired: list[int] = []
        ctrl.panel.empty_submit.connect(lambda: fired.append(1))
        ctrl.panel._submit(send=True)
        wait(app, 100)
        check("Ctrl+Enter on an empty box: the signal and a freak-out",
              fired == [1] and ctrl.bubble._brain.action == "freak", str(ctrl.bubble._brain.action))
        check("…and the ghost goes back to the box", ctrl.bubble._open is False)
        ctrl.cfg["ghost_color"] = "rose"
        ctrl._settings_saved()
        check("saved settings reach the ghost", ctrl.bubble._s["color"] == "rose")
    finally:
        pb.project_input = real
        ctrl.panel.hide()
        ctrl.bubble.hide()


def test_controller(app, pb) -> None:
    print("The Controller")
    import tracker
    runs: list[tuple] = []

    def fake_run(tail, cfg, watcher, mode="", context="", examples=None):
        runs.append((tail, mode, context, examples))
        return list(ITEMS)

    orig = nextprompt.run
    nextprompt.run = fake_run
    try:
        ctrl = pb.Controller(tracker.ClaudeTracker(os.getpid()), new_cfg())
        clock = [100.0]
        ctrl._now = lambda: clock[0]
        tail = "Pár tipp:\nA 10. pont (Folytatási prompt)\n54 minutes ago"

        def feed(t: str, at: float, busy: bool = False, k: str = "Claude desktop:1") -> None:
            clock[0] = at
            ctrl._on_conversation(k, t, busy)

        feed(tail, 100.0)
        feed(tail, 100.0 + nextprompt.STABLE_S + 0.1)
        wait(app, 2000, until=lambda: ctrl.panel.suggestions_shown())
        check("a finished answer: one suggestion call", len(runs) == 1, str(len(runs)))
        check("the suggestions reach the panel", ctrl.panel.suggestions_shown())
        check("the dot shows", ctrl.bubble._suggest is True)
        check("the call gets the panel's mode text, the context and style examples",
              bool(runs) and runs[0][1] == ctrl.panel._mode_text() and isinstance(runs[0][2], str)
              and isinstance(runs[0][3], list))

        feed(tail.replace("54 minutes", "55 minutes"), 200.0)
        feed(tail.replace("54 minutes", "55 minutes"), 200.0 + nextprompt.STABLE_S + 0.1)
        wait(app, 300)
        check("a changing clock is not a new answer: no new call, suggestions stay",
              len(runs) == 1 and ctrl.panel.suggestions_shown(), str(len(runs)))

        ctrl.toggle_panel()
        check("opening the panel clears the dot", ctrl.bubble._suggest is False)
        ctrl.toggle_panel()

        feed(tail + "\nA new answer is being written", 300.0, busy=True)
        check("a new answer starting clears the old suggestions", not ctrl.panel.suggestions_shown())

        ctrl.panel.set_suggestions(ITEMS)
        feed("other chat", 400.0, k="chatgpt.com:2")
        check("another window clears them too", not ctrl.panel.suggestions_shown())

        slow = []

        def slow_run(tail, cfg, watcher, mode="", context="", examples=None):
            time.sleep(0.4)
            slow.append(tail)
            return list(ITEMS)

        nextprompt.run = slow_run
        ctrl._clear_suggestions()
        feed("chat A: the answer", 500.0, k="Claude desktop:1")
        feed("chat A: the answer", 500.0 + nextprompt.STABLE_S + 0.1, k="Claude desktop:1")
        feed("chat B: another chat in the same window", 501.0 + nextprompt.STABLE_S, k="Claude desktop:1")
        wait(app, 1500, until=lambda: bool(slow))
        wait(app, 200)
        check("a late result from the old chat is not shown in the new one",
              bool(slow) and not ctrl.panel.suggestions_shown())
        nextprompt.run = fake_run

        ctrl.panel.sent.emit("fix the zip")
        check("a sent prompt is passed to the watcher", ctrl.answers._sent == "fix the zip")

        ctrl.answers.pause()
        ctrl.panel.settings_saved.emit()
        check("saving the settings resumes after a fatal error", not ctrl.answers.paused)
        ctrl.cfg["next_suggest"] = False
        ctrl.panel.settings_saved.emit()
        check("switched off: the tracker stops reading", ctrl.tracker._reading is False)
    finally:
        nextprompt.run = orig


def test_restore(app, pb) -> None:
    """A passing glitch (a window being minimised or restored, another window for a moment, a
    half-drawn read) must not lose the suggestions for good: the same answer brings them back."""
    print("Restoring the suggestions")
    import tracker
    runs: list[str] = []

    def fake_run(tail, cfg, watcher, mode="", context="", examples=None):
        runs.append(tail)
        return list(ITEMS)

    orig = nextprompt.run
    nextprompt.run = fake_run
    try:
        ctrl = pb.Controller(tracker.ClaudeTracker(os.getpid()), new_cfg())
        clock = [1000.0]
        ctrl._now = lambda: clock[0]

        def feed(t: str, at: float, busy: bool = False, k: str = "Claude Code:7") -> None:
            clock[0] = at
            ctrl._on_conversation(k, t, busy)

        tail = "Here is the plan.\nShall I build it?"
        feed(tail, 1000.0)
        feed(tail, 1000.0 + nextprompt.STABLE_S + 0.1)
        wait(app, 2000, until=lambda: ctrl.panel.suggestions_shown())
        check("the suggestions arrive", ctrl.panel.suggestions_shown() and len(runs) == 1)

        feed("Here is the plan.", 1010.0)                    # half-drawn while the window comes back
        feed(tail, 1011.0)
        check("a half-drawn read: the same answer brings them back", ctrl.panel.suggestions_shown())

        feed("another chat", 1020.0, k="Claude desktop:9")   # another window for a moment
        feed(tail, 1021.0)
        check("another window for a moment: they come back", ctrl.panel.suggestions_shown())

        ctrl.panel.set_target("Claude desktop")               # the surface read wrongly for a moment
        ctrl.panel.set_target("Claude Code")
        feed(tail, 1030.0)
        check("a surface change for a moment: they come back", ctrl.panel.suggestions_shown())
        check("bringing them back costs no new call", len(runs) == 1, str(len(runs)))

        feed(tail + "\nA new answer is being written", 1040.0, busy=True)
        check("a new answer still clears them", not ctrl.panel.suggestions_shown())

        ctrl.cfg["next_suggest"] = False
        ctrl.panel.settings_saved.emit()
        ctrl.cfg["next_suggest"] = True
        ctrl.panel.settings_saved.emit()
        feed(tail, 1050.0)
        check("switched off: nothing is brought back", not ctrl.panel.suggestions_shown())
    finally:
        nextprompt.run = orig


def test_learning() -> None:
    print("Learning")
    for text, sugg in (("zebrafish edited", {"text": "x", "edited": True}),
                       ("quokka unedited", {"text": "quokka unedited", "edited": False})):
        s = journal.new_session("altalanos")
        s["suggestion"] = sugg
        journal.finish(s, "send", text, None)
    m = completer.PhraseModel()
    m.build(str(TMP / "vault"))
    check("an edited suggestion is the user's writing", m.count("zebrafish") > 0)
    check("an unedited one is not learned", m.count("quokka") == 0)


def main() -> int:
    app = QApplication.instance() or QApplication([])
    i18n.set_language("en")
    import app as pb
    test_panel(app, pb)
    test_accept(app, pb)
    test_bubble(app, pb)
    test_controller(app, pb)
    test_ghost_anchor(app, pb)
    test_restore(app, pb)
    test_learning()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
