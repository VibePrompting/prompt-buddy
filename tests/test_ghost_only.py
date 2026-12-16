"""The "Ghost only" appearance: the mirrored field, the menu, the cards and the log, offline.

Run:
    python tests/test_ghost_only.py

No API calls, no window is touched; temporary settings, vault and log.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_ghost_only_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtCore import QEvent, QObject, Qt, Signal  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import analyzer  # noqa: E402
import app as pb  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import theme  # noqa: E402

FAILS: list[str] = []
FINISHED: list[tuple] = []
CALLS: list[str] = []
qapp = QApplication.instance() or QApplication([])
(TMP / "vault").mkdir(exist_ok=True)
i18n.set_language("en")

journal._append = lambda obj: None
journal.finish = lambda s, action, text, scores: FINISHED.append((action, text))
analyzer.score = lambda *a, **k: CALLS.append("score") or {"score": 55, "scores": {}}
analyzer.questions = lambda *a, **k: CALLS.append("questions") or {"questions": [], "covered": [], "filled": []}
analyzer.autofix = lambda *a, **k: CALLS.append("autofix") or []
analyzer.answer_sentence = lambda q, a, *r, **k: f"It is for {a}."

W, TEXT = "Claude desktop:1", "Write a shrot email to the team about the new schedule"
FIX = {"op": "replace", "find": "shrot", "replace": "short", "category": "helyesiras", "reason": "typo"}
ADD = {"op": "append", "find": "", "replace": "Use bullet points.", "category": "format", "reason": "format"}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def spin(n: int = 30) -> None:
    for _ in range(n):
        qapp.processEvents()


def settle(panel) -> None:
    """Waits for the background calls (fakes) and their results."""
    for _ in range(300):
        qapp.processEvents()
        for w in list(panel._workers):
            w.wait(20)
        if not panel._workers:
            break
    spin()


def make(theme_id: str = "ghost_only"):
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme=theme_id, vault_log=False,
               mode="api", fix_level=2)
    panel = pb.InputPanel(lambda *_a: None, cfg)
    panel.learner.allow_edit = panel.learner.allow_question = lambda _c: True
    jobs: list = []
    panel.replace_field.connect(jobs.append)
    panel.jobs = jobs
    FINISHED.clear()
    CALLS.clear()
    return panel


def labels(menu) -> dict:
    return {a.text().split("\t")[0]: a for a in menu.actions() if a.text()}


def test_mirror() -> None:
    print("The mirrored field")
    p = make()
    p.set_field(W, TEXT)
    check("the text arrives and scoring is scheduled", p.edit.toPlainText() == TEXT and p.timer.isActive())
    check("the expensive round is not scheduled", not p.deep_timer.isActive())
    check("no predictive text", not p.ctimer.isActive() and not p.edit.ghost())
    p._maybe_deep(force=True)
    check("the expensive round does not start without the menu", "questions" not in CALLS and not p._deep_busy)
    p.timer.stop()
    p.set_field(W, TEXT)
    check("the same text again does nothing", not p.timer.isActive())
    p.set_field("Claude desktop:2", "Another draft in another window")
    check("another window: nothing is logged", not FINISHED and p.edit.toPlainText().startswith("Another"))

    q = make("clean_card")
    q.edit.setPlainText("my own draft")
    q.apply_theme("ghost_only")
    check("the own draft is put aside", q.edit.toPlainText() == "")
    q.set_field(W, TEXT)
    q.apply_theme("clean_card")
    spin()
    check("… and comes back", q.edit.toPlainText() == "my own draft" and not q.edit.isHidden())
    q.set_field(W, TEXT)
    check("other appearances ignore the field", q.edit.toPlainText() == "my own draft")


def test_log() -> None:
    print("Sent or deleted")
    p = make()
    sent: list[str] = []
    p.sent.connect(sent.append)
    p.set_field(W, TEXT)
    p.set_field(W, "")
    check("emptied: nothing is decided yet", not FINISHED)
    p.note_conversation("an older message")
    check("not in the conversation: still open", not FINISHED)
    p.note_conversation("an older message\n" + TEXT.replace(" team", "\nteam"))
    check("in the conversation: sent", FINISHED == [("send", TEXT)] and sent == [TEXT])
    p = make()
    p.set_field(W, TEXT)
    p._session["analyses"].append({"text": TEXT})
    p.set_field(W, "")
    p._gone_timer.timeout.emit()
    check("never shows up: not sent", FINISHED == [("abandon", "")])


def test_fixes() -> None:
    print("Suggestions")
    p = make()
    p.set_field(W, TEXT)
    p._fix_done([dict(FIX), dict(ADD)], "", 2)
    check("the list has them", len(p.fix_list.rows) == 2)
    p.fix_list.rows[0][1].click()
    job = p.jobs[0]
    check("accept: the exact expected text and part",
          (job.expected, job.op, job.find, job.text) == (TEXT, "replace", "shrot", "short"))
    check("nothing changes before it succeeded", p.edit.toPlainText() == TEXT and len(p._edits) == 2)
    p.fix_list.rows[1][1].click()
    check("one change at a time", len(p.jobs) == 1)
    p.on_replaced(False, "changed", None)
    check("failed: the suggestion stays", len(p._edits) == 2)
    p.fix_list.rows[0][1].click()
    fixed = TEXT.replace("shrot", "short")
    p.on_replaced(True, "", fixed)
    check("succeeded: the text and the list follow", p.edit.toPlainText() == fixed and len(p._edits) == 1)
    p.timer.stop()
    p.set_field(W, fixed)
    check("our own change is not seen as typing", not p.timer.isActive() and len(p._edits) == 1)
    p.fix_list.rows[0][1].click()
    check("a sentence goes to the end on a new line", p.jobs[-1].op == "append" and p.jobs[-1].text == "\nUse bullet points.")
    p.on_replaced(True, "", fixed + "\nUse bullet points.")
    msgs: list[str] = []
    p.notice.connect(msgs.append)
    p._change_field("all", "x", lambda: None)
    p.on_replaced(False, "The text has changed", None)
    check("a failure without a card is a notice", msgs == ["The text has changed"])


def test_rewrite_and_answers() -> None:
    print("Rewrite and answers")
    p = make()
    p.set_field(W, TEXT)
    p._improved_for = ""
    started: list[int] = []
    p._start_rewrite = lambda: started.append(1)
    p.show_view("rewrite")
    res = {"text": "Better prompt", "after": {"score": 90, "scores": {}}}
    p._rewrite_done(res, "")
    p._sync_view()
    check("the finished rewrite is shown", not p.preview.isHidden() and not p.pv_row.isHidden())
    p.show_view("rewrite")
    check("opening it again does not pay again", len(started) == 1 and p._rewrite_ready())
    p._use_improved()
    check("use it: the whole field", (p.jobs[-1].op, p.jobs[-1].text, p.jobs[-1].expected) == ("all", "Better prompt", TEXT))
    p.on_replaced(True, "", "Better prompt")
    check("then its score counts", p._scores["score"] == 90 and p.edit.toPlainText() == "Better prompt")
    p.set_field(W, "Better prompt, typed on")
    p.show_view("rewrite")
    check("a changed text is rewritten anew", len(started) == 2)

    p = make()
    p.set_field(W, TEXT)
    p._qs = [{"id": "a", "question": "Who is it for?", "options": ["managers"], "multi": False, "why": "",
              "sel": ["managers"], "own": "", "mindegy": False}]
    p._add_answers()
    p._add_answers()
    settle(p)
    check("an answer goes to the end, once", len(p.jobs) == 1 and p.jobs[0].op == "append"
          and p.jobs[0].text == " It is for managers.", str(p.jobs))


def test_menu_and_cards() -> None:
    print("Menu and cards")
    p = make()
    m = labels(p.build_ghost_menu())
    check("empty field: rewrite, suggestions, questions and score are off",
          not any(m[x].isEnabled() for x in ("Rewrite", "Suggestions", "Questions", "Score", "Save prompt")))
    check("saved prompts, mode, fix level and settings are there",
          all(x in m for x in ("Saved prompts", "Mode", "Fix level", "Settings")))
    p.set_suggestions([{"text": "Fix the & tests", "score": None}])
    check("next-prompt suggestions are in the menu", "Fix the && tests" in labels(p.build_ghost_menu()))
    p._accept_suggestion(0)
    check("… and go into the empty field", (p.jobs[-1].op, p.jobs[-1].expected) == ("all", ""))
    p.on_replaced(False, "x", None)

    p.set_field(W, TEXT)
    p.build_ghost_menu()
    settle(p)
    check("opening the menu starts one expensive round", CALLS.count("questions") == 1 and CALLS.count("autofix") == 1)
    p.build_ghost_menu()
    settle(p)
    check("the same text does not start another", CALLS.count("questions") == 1)
    p.show_view("fixes")
    p._sync_view()
    check("no result: the card says so", p.status.text() == i18n.t("gm_no_fixes"), p.status.text())

    p._fix_done([dict(FIX)], "", 2)
    p._scores = {"score": 55, "scores": {}}
    p._qs = [{"id": "a", "question": "Who?", "options": ["x"], "multi": False, "why": "", "sel": [], "own": "",
              "mindegy": False}]
    parts = {"fixes": p.fix_list, "questions": p.questions, "score": p.score_view, "saved": p.page_saved}
    cards: list[int] = []
    p.want_card.connect(lambda: cards.append(1))
    for name, part in parts.items():
        p.show_view(name)
        p._render_scores(p._scores)
        p._show_questions()
        p._sync_view()
        others = [n for n, w in parts.items() if n != name and not w.isHidden()]
        check(f"card {name}: only its own part", not part.isHidden() and not others
              and p.edit.isHidden() and p.bottom.isHidden(), str(others))
    check("every view asks for the card", len(cards) == len(parts))
    p.place_card(400)
    p.show()
    p._qs = [dict(p._qs[0], id=str(i)) for i in range(3)]
    p._show_questions()
    p.show_view("questions")
    QTest.qWait(80)
    check("the card is as high as its questions", p.height() >= p.layout().totalHeightForWidth(p.width()) > 250,
          f"{p.height()}")
    p.grab()
    p.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    check("Esc closes the card", not p.isVisible())


class FakeTracker(QObject):
    changed, delivered = Signal(object), Signal(bool, str)
    conversation, field = Signal(str, str, bool), Signal(str, str)
    replaced, focused = Signal(bool, str, object), Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.fielding = None
        self.passed = []

    def deliver(self, *_a): pass
    def remeasure(self): pass
    def set_reading(self, _on): pass
    def replace(self, _job): pass
    def set_field_reading(self, on): self.fielding = on
    def set_covering(self, on): self.covering = on
    def pass_key(self, job): self.passed.append(job)


def test_controller() -> None:
    print("Controller")
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="ghost_only", vault_log=False)
    tr = FakeTracker()
    c = pb.Controller(tr, cfg)
    check("the field is read in this appearance", tr.fielding is True)
    c.toggle_panel()
    check("a click opens the menu, not the panel", c._menu is not None and not c.panel_wanted)
    c._menu.close()
    c.panel.apply_theme("clean_card")
    check("… and not read in the others", tr.fielding is False)
    c.panel.apply_theme("ghost_only")
    check("the live preview switches it on again", tr.fielding is True and not c.panel_wanted)


def test_ghost_stands_still() -> None:
    print("The ghost stands still while its menu or a card is open")
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="ghost_only", vault_log=False)
    c = pb.Controller(FakeTracker(), cfg)
    b, brain = c.bubble, c.bubble._brain
    b._timer.stop()
    clock = [0.0]
    b._now = lambda: clock[0]
    b.set_anchor(100, 900, 500, False)

    def run(ms: int) -> set:
        """Where the ghost was and how it looked, step by step."""
        seen = set()
        for _ in range(ms // 33):
            clock[0] += 33
            b._advance()
            img = b.grab().toImage()
            seen.add((b.x(), b.y(), bytes(img.constBits())))
        return seen

    def settle() -> None:
        QTest.qWait(20)                         # the state follows in the next round of the event loop

    def walk() -> None:
        brain.action, brain._target, brain._returning, brain._pause_until = None, 700.0, False, 0.0

    walk()
    check("it walks while nothing is open", len({s[0] for s in run(600)}) > 5)
    for i in range(3):
        walk()
        run(200)
        c.toggle_panel()
        settle()
        check(f"menu open ({i + 1}.): nothing moves", len(run(12000)) == 1)
        if i == 1:
            QTest.keyClick(c._menu, Qt.Key_Escape)
        else:
            c._menu.close()
        settle()
        check("… closed: it walks on", not c._menu.isVisible() and len({s[0] for s in run(600)}) > 5)
        c._menu_closed = 0.0
    b.react("flip")
    run(400)
    c.toggle_panel()
    settle()
    check("a click during a flip: it stands on its feet", brain.action is None and len(run(2000)) == 1)
    b.react("hop")
    check("a reaction does not move it meanwhile", len(run(1000)) == 1)
    c._hide_all = lambda: None                  # no chat window here: it would hide the card at once
    c._menu.close()                             # an entry opens a card: the menu closes first
    c.panel.show()
    c.panel.activateWindow()
    settle()
    walk()
    check("a card keeps it still too", c.panel.isVisible() and len(run(2000)) == 1)
    c.panel.hide()
    settle()
    walk()
    check("… and it moves again after the card", len({s[0] for s in run(600)}) > 5)


def test_settings() -> None:
    print("Settings")
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="clean_card")
    d = pb.SettingsDialog(cfg)
    check("the note is hidden for other appearances", d.ghost_only_note.isHidden())
    d.theme_combo.setCurrentIndex(d.theme_combo.findData("ghost_only"))
    check("… and shown for this one", not d.ghost_only_note.isHidden())
    theme.set_current("ghost_only")
    check("discreet() tells the kind", theme.discreet() == "ghost")
    theme.set_current("classic")
    check("… and is empty for the others", theme.discreet() == "")


if __name__ == "__main__":
    for fn in (test_mirror, test_log, test_fixes, test_rewrite_and_answers, test_menu_and_cards,
               test_controller, test_ghost_stands_still, test_settings):
        fn()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    sys.stdout.flush()
    os._exit(1 if FAILS else 0)
