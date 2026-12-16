"""Overlay target and predictive text (bugs of 2026-10-31), offline.

Bugs 1 and 4: in VS Code the tracker kept the old input (in a hidden tab); the old element gives
   its old position and brings that tab forward when sending. Here the deciding functions
   (focused input, the content visible at the input's position) with fake UIA elements; the live
   case: tests/live_tracker_tabs.py.
Bug 2: the AI continuation stuck to the finished word ("why it" + "doesn't" → "itdoesn't"),
   repeated the text already written, or stopped mid-word.

Run:
    python tests/test_overlay_target.py

Runs without API and UIA. Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import analyzer  # noqa: E402
import completer  # noqa: E402
import tracker  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


# -- bug 2: predictive text ---------------------------------------------------------
def test_strip_echo() -> None:
    print("Cutting off the repeated end of the text (strip_echo)")
    cases = [
        ("tell me why it", "it doesn't work as expected", " doesn't work as expected"),
        ("a fájlokat a Dokum", "Dokumentumok mappába", "entumok mappába"),
        ("highlight the action ", "action items and owners", " items and owners"),
        ("helper app aimed at English-speaking developers ", "app aimed at English-speaking developers with timelines",
         " with timelines"),
        ("ezért a kampány", "kampány célzott üzeneteket", " célzott üzeneteket"),
        ("ezért a kampány,", "kampány, célzott üzeneteket", " célzott üzeneteket"),
        ("price, latency and", "latency and features", " features"),
        ("Why It", "it Works", " Works"),
    ]
    for text, out, want in cases:
        got = completer.strip_echo(text, out)
        check(f"{text[-22:]!r} + {out[:24]!r}", got == want, repr(got))
    check("does not repeat the end of the text: None", completer.strip_echo("tell me why it", "doesn't work") is None)
    check("empty answer: None", completer.strip_echo("tell me why it", "") is None)
    check("does not invent a suffix for a finished word unless it is a half word",
          completer.strip_echo("highlight the action ", "actions for each") is None)


def _fake(text: str, stop: str = "end_turn"):
    calls = []

    def fake(model, system, user, max_tokens, schema=None, effort=None, timeout=None, kind=""):
        calls.append({"max_tokens": max_tokens, "kind": kind})
        return text, stop
    fake.calls = calls
    return fake


def test_llm_complete() -> None:
    print("AI continuation (llm_complete, fake model answer)")
    cfg = {"complete_model": "x", "analyze_model": "x"}
    orig = analyzer._ask_full
    try:
        cases = [
            ("Can you review this function and tell me why it", "it doesn't work as expected", "end_turn",
             " doesn't work as expected", "kész szó után szóközzel (nem 'itdoesn't')"),
            ("Can you review this function and tell me why it", "doesn't work as expected", "end_turn",
             "", "nem ismételte a szót: nem dönthető el, nincs javaslat (nem ragaszt)"),
            ("Másold át a PDF fájlokat a Dokum", "Dokumentumok mappába.", "end_turn",
             "entumok mappába.", "félszó folytatása"),
            ("Summarize the notes and highlight the action ", "items with owners", "end_turn",
             "items with owners", "szóköz után: a nem ismétlő válasz is jó"),
            ("Summarize the notes and highlight the action ", "action items with owners", "end_turn",
             "items with owners", "szóköz után: az ismétlés levágva, nincs dupla szóköz"),
            ("Write an email to the team about", "about the release date and the risks of", "max_tokens",
             " the release date and the risks", "korláton megszakadt: a csonka utolsó szó le"),
            ("Write an email to the team about", "about", "end_turn", "", "csak ismétlés: üres"),
            ("Írj levelet a csapatnak,", "csapatnak, hogy holnap", "end_turn", " hogy holnap",
             "írásjel után: a megismételt vessző nélkül"),
            ("Write a summary for the team", '"team about the release"', "end_turn",
             " about the release", "idézőjel nélkül"),
        ]
        for text, out, stop, want, name in cases:
            analyzer._ask_full = fake = _fake(out, stop)
            got = completer.llm_complete(text, cfg)
            check(name, got == want, repr(got))
        check(f"max_tokens = {completer.COMPLETE_MAX_TOKENS}, call type: complete",
              fake.calls[-1] == {"max_tokens": completer.COMPLETE_MAX_TOKENS, "kind": "complete"})
        check("the system prompt asks to repeat the last word", "LAST WORD" in completer.COMPLETE_SYSTEM)
    finally:
        analyzer._ask_full = orig


# -- bugs 1 and 4: target -----------------------------------------------------------
class FakeCtrl(SimpleNamespace):
    """Fake UIA element: type, class, rect, parent."""

    def __init__(self, cls="", ctype="EditControl", rect=(0, 0, 0, 0), parent=None):
        l, t, r, b = rect
        super().__init__(ClassName=cls, ControlTypeName=ctype, _parent=parent,
                         BoundingRectangle=SimpleNamespace(left=l, top=t, right=r, bottom=b))

    def GetParentControl(self):
        return self._parent


CODE = tracker.TARGETS[2]
HWND = 4242


def _patch(fg: int, focused=None, at_point=None, root: int = HWND):
    tracker.user32 = SimpleNamespace(GetForegroundWindow=lambda: fg, WindowFromPoint=lambda pt: 77,
                                     GetAncestor=lambda h, flag: root)
    tracker.auto = SimpleNamespace(GetFocusedControl=lambda: focused,
                                   ControlFromPoint=lambda x, y: at_point)


def test_target() -> None:
    print("Target: the focused chat, the content visible at the input's position")
    real_user32, real_auto, real_opened = tracker.user32, tracker.auto, tracker._opened_in
    try:
        a = FakeCtrl("messageInput_cKsPxg", rect=(78, 957, 756, 997))          # side bar
        b = FakeCtrl("messageInput_cKsPxg", rect=(743, 1025, 1422, 1065))      # editor tab
        T = tracker.ClaudeTracker
        _patch(HWND, focused=b)
        check("the focused Claude input becomes the active chat", T._focused_input(HWND, CODE) is b)
        _patch(HWND, focused=FakeCtrl("monaco-editor", ctype="EditControl"))
        check("focus on a code editor: no switch", T._focused_input(HWND, CODE) is None)
        _patch(HWND, focused=FakeCtrl("messageInput_x", ctype="ButtonControl"))
        check("not an edit box: no switch", T._focused_input(HWND, CODE) is None)
        _patch(999, focused=b)
        check("another window in the foreground (e.g. our own panel): no switch",
              T._focused_input(HWND, CODE) is None)
        _patch(HWND, focused=None)
        check("no focused element: no switch", T._focused_input(HWND, CODE) is None)

        para = FakeCtrl("", ctype="TextControl", parent=a)
        _patch(HWND, at_point=para)
        check("the input itself at its position (through a paragraph): valid", T._input_at(a, HWND, CODE) is a)
        _patch(HWND, at_point=b)
        check("ANOTHER chat's input at the old position: switch to it", T._input_at(a, HWND, CODE) is b)
        other = FakeCtrl("view-lines", ctype="GroupControl",
                         parent=FakeCtrl("editor", ctype="PaneControl"))
        _patch(HWND, at_point=other)
        check("other content at the old position (hidden tab): False", T._input_at(a, HWND, CODE) is False)
        _patch(HWND, at_point=para, root=555)
        check("covered by our own panel or another window: undecidable (None)",
              T._input_at(a, HWND, CODE) is None)
        _patch(HWND, at_point=None)
        check("no element at the point: None", T._input_at(a, HWND, CODE) is None)
        check("zero-size (gone) element: False", T._input_at(FakeCtrl("messageInput_x"), HWND, CODE) is False)

        print("An open menu of the app over the input box")

        def el(role, rect=(0, 0, 0, 0), parent=None):
            c = FakeCtrl("", "GroupControl", rect, parent)
            c.Element = SimpleNamespace(CurrentAriaRole=role)
            return c

        def look(focused, opened=False, fg=HWND) -> bool:
            _patch(fg, focused=focused)
            tracker.auto.ControlsAreSame = lambda x, y: x is y
            tracker._opened_in = lambda _b: opened
            return T._popup_open(HWND, a, box)
        box = el("group", (497, 1917, 1601, 2064))
        menu = el("menu", (1098, 1854, 1480, 1999), el("document"))
        page = FakeCtrl("", "GroupControl", (0, 0, 3840, 2088))
        around = FakeCtrl("", "GroupControl", (1635, 1962, 2787, 2080), page)
        small = FakeCtrl("rounded-composer", "GroupControl", (1635, 1962, 2787, 2028), around)
        check("the button row under the box belongs to it, the page does not", tracker._with_rows(small) is around)
        line = (1701, 1979, 2775, 2011)
        check("buttons on the text line's end and start stay free", tracker.beside_buttons(
            line, [(2706, 1974, 2748, 2016), (2748, 1974, 2769, 2016), (1690, 1974, 1720, 2016)])
            == (1724, 1979, 2702, 2011))
        check("buttons elsewhere in the box do not matter", tracker.beside_buttons(
            line, [(1647, 1974, 1689, 2016), (2300, 2020, 2400, 2050)]) == line)
        check("a button of the box is expanded", look(None, opened=True))
        check("… also while our own window is in front", look(None, opened=True, fg=999))
        check("the focus is in a menu over the box", look(el("menuitem", parent=menu)))
        check("a menu in the sidebar, beside the box: no", not look(el("menuitem", parent=el("menu", (0, 300, 400, 600)))))
        check("the focus is on a button of the box: no", not look(el("button", parent=box)))
        check("the focus is in the page: no", not look(el("button", parent=el("main", parent=el("document")))))
        check("another app in front: no", not look(el("menuitem", parent=menu), fg=999))
    finally:
        tracker.user32, tracker.auto, tracker._opened_in = real_user32, real_auto, real_opened


def main() -> int:
    test_strip_echo()
    test_llm_complete()
    test_target()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
