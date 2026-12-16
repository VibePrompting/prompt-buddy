"""The "Chameleon" appearance: colour sampling, the cover, its keys, stepping aside and back, offline.

Run:
    python tests/test_chameleon.py

No API calls, no real window is touched; temporary settings, vault and log.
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

TMP = Path(tempfile.mkdtemp(prefix="pb_chameleon_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt, Signal  # noqa: E402
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import analyzer  # noqa: E402
import app as pb  # noqa: E402
import chameleon  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import theme  # noqa: E402
import tracker  # noqa: E402

FAILS: list[str] = []
CALLS: list[str] = []
qapp = QApplication.instance() or QApplication([])
(TMP / "vault").mkdir(exist_ok=True)
i18n.set_language("en")
journal._append = lambda obj: None
journal.finish = lambda *a: None
analyzer.score = lambda *a, **k: CALLS.append("score") or {"score": 55, "scores": {}}
analyzer.questions = lambda *a, **k: CALLS.append("questions") or {"questions": [], "covered": [], "filled": []}
analyzer.autofix = lambda *a, **k: CALLS.append("autofix") or []

KEY = "Claude desktop:7"
WIN, BOX, LINE = (0, 0, 800, 600), (100, 400, 700, 466), (130, 417, 670, 439)
DARK = chameleon.Look((48, 48, 48), (80, 80, 80))
FIX = {"op": "replace", "find": "shrot", "replace": "short", "category": "helyesiras", "reason": "typo"}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeTracker(QObject):
    changed, delivered = Signal(object), Signal(bool, str)
    conversation, field = Signal(str, str, bool), Signal(str, str)
    replaced, focused = Signal(bool, str, object), Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.sent, self.passed, self.covering, self.fielding = [], [], None, None

    def deliver(self, text, send): self.sent.append((text, send))
    def remeasure(self): pass
    def set_reading(self, _on): pass
    def replace(self, _job): pass
    def set_field_reading(self, on): self.fielding = on
    def set_covering(self, on): self.covering = on
    def pass_key(self, job): self.passed.append(job)


FRONT: list[int] = []
TYPED: list = []


def controller(theme_id: str = "chameleon"):
    """A controller over an imagined Claude window, with the colour reading replaced."""
    pb.window_rect = lambda _h: WIN
    pb.frame_rect = lambda _h: WIN
    pb.set_foreground = FRONT.append
    pb.keys_held = lambda: False
    pb.foreground_is = lambda _h: True
    pb.key_combo = lambda *v: TYPED.append(v)
    pb.type_char = TYPED.append
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme=theme_id, vault_log=False,
               complete_mode="off", edge_glow=False)
    tr = FakeTracker()
    c = pb.Controller(tr, cfg)
    c.watcher.watch = lambda *_a: None
    c._cover_timer.stop()
    c.look = DARK
    c._read_look = lambda: c.look
    tr.changed.emit(tracker.State(visible=True, hwnd=7, input=BOX, measured_win=WIN, target="Claude desktop",
                                  text=LINE, font=("Segoe UI", 11.5)))
    return c, tr


def in_use(c, tr) -> None:
    tr.field.emit(KEY, "")
    c._cover_tick()
    QTest.qWait(50)


def press(p, key, mods=Qt.NoModifier, text="", vk=0) -> bool:
    return p.eventFilter(p.edit, QKeyEvent(QEvent.KeyPress, key, mods, 0, vk, 0, text))


def pixels(fill: str, w: int = 600, h: int = 66, paint=None) -> bytes:
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor(fill))
    if paint:
        p = QPainter(img)
        paint(p)
        p.end()
    return bytes(img.constBits())


def test_look() -> None:
    print("The box's colour")
    cover = QRect(30, 17, 540, 22)

    def drawn(p) -> None:
        p.fillRect(cover, QColor("#ff0000"))           # what our cover shows must not count
        p.fillRect(0, 0, 1, 66, QColor("#505050"))
        p.fillRect(540, 45, 30, 15, QColor("#d97757"))
    look = chameleon.look_of(pixels("#303030", paint=drawn), 600, 66, [cover])
    check("fill and border are found beside the cover", look is not None and look.fill == (48, 48, 48)
          and look.border == (80, 80, 80), str(look))
    check("… and it is dark", look.dark and not chameleon.Look((250, 250, 250), (0, 0, 0)).dark)

    def stripes(p) -> None:
        for i in range(0, 600, 10):
            p.fillRect(i, 0, 10, 66, QColor(i % 256, 255 - i % 256, (i * 7) % 256))
    check("uneven colours: none", chameleon.look_of(pixels("#303030", paint=stripes), 600, 66, []) is None)
    check("everything covered: none",
          chameleon.look_of(pixels("#303030"), 600, 66, [QRect(0, 0, 600, 66)]) is None)


def test_cover() -> None:
    print("The cover")
    c, tr = controller()
    p, w = c.panel, c.panel.cover_win
    check("the field is read and watched", tr.fielding is True and tr.covering is True)
    check("until the app's field is known, it is not in use", p.aside() and not w.isVisible())
    in_use(c, tr)
    check("an empty field: it is there", not p.aside() and w.isVisible() and p.edit.parent() is w)
    check("the panel itself is not shown", not p.isVisible())
    check("no hint of our own over the app's", p.edit.placeholderText() == "")
    check("only over the text line", QRect(98, 390, 604, 80).contains(w.geometry())
          and w.height() < 40, str(w.geometry()))
    check("the cards follow the dark app", theme.current() is theme.DARK["chameleon"])
    img = w.grab().toImage()
    check("empty: practically clear", img.pixelColor(300, 10).alpha() <= 1, str(img.pixelColor(300, 10).getRgb()))
    p.edit.setPlainText("Hello")
    QTest.qWait(50)
    img = w.grab().toImage()
    check("with text: the box's colour", img.pixelColor(400, 5).getRgb() == (48, 48, 48, 255),
          str(img.pixelColor(400, 5).getRgb()))
    low = p.edit.mapToGlobal(p.edit.rect().bottomLeft()).y()
    p.edit.setPlainText("One\nTwo\nThree\nFour")
    QTest.qWait(80)
    line = p.edit.fontMetrics().lineSpacing()
    check("more lines: it grows upwards by whole lines", w.grown() == 3 * line and w.y() == 400 - 3 * line,
          f"{w.grown()} {w.y()}")
    check("… the last line stays in place", abs(p.edit.mapToGlobal(p.edit.rect().bottomLeft()).y() - low) <= 1)
    check("… over the whole width of the box", w.x() == 100 and w.width() == 600)
    check("… and the ghost sits on its top", abs(c.bubble._anchor[2] - w.y()) <= 1)
    check("the app's buttons stay free", w.geometry().bottom() < 445, str(w.geometry()))
    c.look = None
    c._cover_tick()
    check("no colour while there is text: it stays", not p.aside())
    p.edit.clear()
    c._cover_tick()
    check("no colour and empty: it steps aside", p.aside() and not w.isVisible())
    tr.changed.emit(tracker.State())
    check("the app in the background: hidden", not w.isVisible())


def test_keys() -> None:
    print("Keys")
    c, tr = controller()
    in_use(c, tr)
    p = c.panel
    p.edit.setPlainText("First")
    p.edit.moveCursor(p.edit.textCursor().MoveOperation.End)
    press(p, Qt.Key_Return, Qt.ShiftModifier, "\r")
    check("Shift+Enter: a new line", p.edit.toPlainText() == "First\n" and not tr.sent)
    press(p, Qt.Key_Return, text="\r")
    check("Enter sends", tr.sent == [("First", True)])
    c._field = (KEY, "")
    tr.delivered.emit(True, "ok")
    check("sent: empty again and still in use", p.edit.toPlainText() == "" and not p.aside())
    tr.field.emit(KEY, "First")
    check("the app clears the sent text late: not a draft", not p.aside())

    TYPED.clear()
    c._grab = (time.monotonic() - 60, 0)
    for what, args, want in (
            ("/ in the empty box", (Qt.Key_Slash, Qt.ShiftModifier, "/"), "/"),
            ("a letter right after it", (Qt.Key_C, Qt.NoModifier, "c"), "c"),
            ("AltGr @ in the empty box", (Qt.Key_At, Qt.ControlModifier | Qt.AltModifier, "@"), "@"),
            ("Esc in the empty box", (Qt.Key_Escape, Qt.NoModifier, "\x1b", 0x1B), (0x1B,)),
            ("Shift+Tab in the empty box", (Qt.Key_Backtab, Qt.ShiftModifier, "", 0x09), (0x10, 0x09)),
            ("Ctrl+N", (Qt.Key_N, Qt.ControlModifier, "\x0e", 0x4E), (0x11, 0x4E))):
        done = press(p, *args)
        check(f"{what}: goes to the app", done and TYPED[-1:] == [want], str(TYPED[-1:]))
    check("… and leaves its field the keyboard for a moment", c._no_grab > time.monotonic())
    p._handing = 0.0
    press(p, Qt.Key_C, text="c")
    check("a letter later: ours", TYPED[-1] == (0x11, 0x4E))
    p.edit.setPlainText("mail")
    n = len(TYPED)
    press(p, Qt.Key_Slash, Qt.ShiftModifier, "/")
    press(p, Qt.Key_Left)
    press(p, Qt.Key_Z, Qt.ControlModifier, "\x1a")
    press(p, Qt.Key_BraceLeft, Qt.ControlModifier | Qt.AltModifier, "{")
    check("inside a text they are ours", len(TYPED) == n)

    c2, _tr = controller("clean_card")
    c2.panel.edit.setPlainText("First")
    check("other appearances: Enter stays a new line", press(c2.panel, Qt.Key_Return, text="\r") is False)


def test_aside() -> None:
    print("Stepping aside and back")
    c, tr = controller()
    in_use(c, tr)
    p, w = c.panel, c.panel.cover_win
    p.edit.setPlainText("My text")
    tr.field.emit(KEY, "A draft in another chat")
    check("the app's field has a draft: aside, as in Ghost only", p.aside() and p._discreet == "ghost"
          and not w.isVisible() and p.edit.toPlainText() == "A draft in another chat")
    c._cover_tick()
    check("… and it stays so while the draft is there", p.aside())
    tr.field.emit(KEY, "")
    c._cover_tick()
    QTest.qWait(50)
    check("the field is empty: back, with our own text", not p.aside() and w.isVisible()
          and p.edit.toPlainText() == "My text")
    sent: list[str] = []
    p.sent.connect(sent.append)
    p.note_conversation("… A draft in another chat")
    check("… and the prompt that left the app's field still counts as sent", sent == ["A draft in another chat"])

    p.edit.clear()
    FRONT.clear()
    tr.focused.emit(KEY, "")
    check("the app's empty field gets the keyboard: we take it", FRONT == [int(w.winId())])
    p.edit.setPlainText("llo")
    tr.field.emit(KEY, "H")
    tr.field.emit(KEY, "He")
    check("keys that went to the app meanwhile are merged", p.edit.toPlainText() == "Hello" and not p.aside())
    FRONT.clear()
    tr.focused.emit(KEY, "He")
    check("a field with text keeps the keyboard", not FRONT)

    pb.foreground_is = lambda _h: False
    for _ in range(8):
        tr.focused.emit(KEY, "")
    check("refused by Windows: it stops trying", len(FRONT) == pb.GRAB_TRIES, str(len(FRONT)))
    pb.foreground_is = lambda _h: True


def test_help() -> None:
    print("Suggestions, menu and leaving")
    c, tr = controller()
    in_use(c, tr)
    p, w = c.panel, c.panel.cover_win
    CALLS.clear()
    p.edit.setPlainText("Write a shrot email to the team about the new schedule")
    p.timer.start(0)
    QTest.qWait(300)
    check("typing starts only the score", CALLS == ["score"], str(CALLS))
    p._fix_done([dict(FIX)], "", 2)
    QTest.qWait(50)
    check("the suggestion is marked in the text, with its bubble", len(p.edit.extraSelections()) == 1
          and p.cover_tip.isVisible() and p.cover_tip.geometry().bottom() < w.geometry().bottom())
    press(p, Qt.Key_Tab, text="\t")
    check("Tab accepts it", "short email" in p.edit.toPlainText() and not p.cover_tip.isVisible())
    c.toggle_panel()
    check("the ghost's menu is the same", c._menu.isVisible()
          and any(a.text().startswith(i18n.t("gm_rewrite")) for a in c._menu.actions()))
    c._menu.close()
    p._improved, p._after = "Better text", None
    p._use_improved()
    check("a rewrite goes into the cover, unsent", p.edit.toPlainText() == "Better text" and not tr.sent)
    p.show_view("score")
    p._sync_view()
    check("a card does not take the editor away", p.edit.parent() is w and not p.edit.isHidden())
    p.hide()

    p.apply_theme("clean_card")
    check("another appearance: the editor is back in the card, with its text", p.edit.parent() is not w
          and not w.isVisible() and p.edit.toPlainText() == "Better text" and not p.edit.isHidden()
          and tr.covering is False and tr.fielding is False)
    check("… and the colours follow the setting again", theme.current() is theme.THEMES["clean_card"])
    p.apply_theme("chameleon")
    p.apply_theme("ghost_only")
    check("Ghost only: the editor is not in the cover", p.edit.parent() is not w and p._discreet == "ghost")
    d = pb.SettingsDialog(dict(p.cfg, panel_theme="chameleon"))
    check("Settings tells about it", not d.chameleon_note.isHidden() and d.ghost_only_note.isHidden())


def state(**kw) -> tracker.State:
    """The imagined Claude window's state with some of its parts changed."""
    return tracker.State(**{**dict(visible=True, hwnd=7, input=BOX, measured_win=WIN, target="Claude desktop",
                                   text=LINE, font=("Segoe UI", 11.5)), **kw})


def test_out_of_the_way() -> None:
    print("Nothing of the app is covered")
    c, tr = controller()
    in_use(c, tr)
    p, w = c.panel, c.panel.cover_win
    p.edit.setPlainText("Write a shrot email to the team about the new schedule")
    p._fix_done([dict(FIX)], "", 2)
    QTest.qWait(50)
    shown = w.isVisible() and p.cover_tip.isVisible() and c.bubble.isVisible()
    tr.changed.emit(state(popup=True))
    QTest.qWait(50)
    check("a menu of the app opens: the text box, its bubble and the ghost make way", shown and not w.isVisible()
          and not p.cover_tip.isVisible() and not c.bubble.isVisible())
    p._relayout()
    c._cover_tick()
    QTest.qWait(80)
    check("… and stay away while it is open", not w.isVisible() and not p.cover_tip.isVisible() and not p.aside())
    FRONT.clear()
    tr.focused.emit(KEY, "")
    check("… without taking the keyboard", not FRONT)
    tr.changed.emit(state())
    QTest.qWait(50)
    check("the menu closes: back with the text", w.isVisible() and c.bubble.isVisible()
          and p.edit.toPlainText().startswith("Write a shrot"))

    # the text line and the buttons in one row, as in Claude's small box: "+" on the left, send on the right
    p.edit.setPlainText("One\nTwo\nThree")
    QTest.qWait(80)

    def covered(x: int, y: int) -> bool:
        at = w.mapFromGlobal(QPoint(x, y))
        return w.rect().contains(at) and (w.mask().isEmpty() or w.mask().contains(at))
    check("a taller text leaves the buttons beside the text line free", not covered(112, 428) and not covered(690, 428))
    check("… and covers its own line and the lines above", covered(400, 428) and covered(112, 395) and covered(690, 395))
    p.edit.setPlainText("One")
    QTest.qWait(80)
    check("one line again: no hole is left", covered(400, 428) and w.mask().isEmpty())


def test_screens() -> None:
    print("Window sizes and screens")
    c, tr = controller()
    in_use(c, tr)
    p, w = c.panel, c.panel.cover_win
    up = {"input": (100, 90, 700, 156), "text": (130, 107, 670, 129)}
    tr.changed.emit(state(**up))
    p.edit.setPlainText("\n".join(f"line {i}" for i in range(40)))
    QTest.qWait(120)
    check("a box near the top of the screen: the long text stays on the screen", w.y() >= 0 and w.grown() > 0, str(w.geometry()))
    check("… and can be scrolled", p.edit.verticalScrollBar().maximum() > 0)
    tr.changed.emit(state())
    QTest.qWait(120)
    check("more room: it is taller again", w.grown() > 100, str(w.grown()))
    tr.changed.emit(state(**up))
    QTest.qWait(80)
    p._qs = [{"id": str(i), "question": f"Question {i}?", "options": ["x"], "multi": False, "why": "", "sel": [],
              "own": "", "mindegy": False} for i in range(4)]
    p._show_questions()
    p.show_view("questions")
    QTest.qWait(120)
    check("a tall card stays on the screen too", p.isVisible() and p.card.mapToGlobal(QPoint(0, 0)).y() >= 0,
          str(p.card.mapToGlobal(QPoint(0, 0)).y()))
    p.hide()

    p.edit.setPlainText("One")
    pb.window_rect = lambda _h: (0, 0, 800, 420)
    tr.changed.emit(state(measured_win=(0, 0, 800, 420)))
    check("the window is too low for the box: nothing hangs outside it", not w.isVisible())
    pb.window_rect = lambda _h: WIN
    tr.changed.emit(state())
    check("… and it is back when the box is in view", w.isVisible())

    class Screen:
        def __init__(self, x, y, width, height, dpr):
            self._g, self._d = QRect(x, y, width, height), dpr

        def geometry(self): return self._g
        def devicePixelRatio(self): return self._d
    one, two = Screen(0, 0, 2560, 1440, 1.5), Screen(3840, 0, 1920, 1080, 1.0)
    check("a point on the scaled main screen", pb.to_logical(3000, 1500, [one, two]) == (2000.0, 1000.0))
    check("… on the plain second screen", pb.to_logical(4000, 100, [one, two]) == (4000.0, 100.0))
    plain, big = Screen(0, 0, 1920, 1080, 1.0), Screen(1920, 0, 2560, 1440, 1.5)
    check("a scaled second screen: counted from its own corner", pb.to_logical(2070, 300, [plain, big]) == (2020.0, 200.0),
          str(pb.to_logical(2070, 300, [plain, big])))
    check("just outside every screen (a maximised window's edge): the nearest one",
          pb.to_logical(5771, -11, [plain, big])[0] > 4480)


if __name__ == "__main__":
    for fn in (test_look, test_cover, test_keys, test_aside, test_help, test_out_of_the_way, test_screens):
        fn()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    sys.stdout.flush()
    os._exit(1 if FAILS else 0)
