"""Overlay-célpont és szövegjóslás (2026-10-31-i hibák), offline.

1. és 4. hiba: VS Code-ban a tracker a régi (rejtett fülbeli) mezőt tartotta meg; a régi elem a
   régi helyét adja, és küldéskor azt a fület hozza elő. Itt a döntő függvények (fókuszban lévő
   mező, a mező helyén látható tartalom) hamis UIA-elemekkel; az élő eset:
   tests/live_tracker_tabs.py.
2. hiba: az AI-folytatás ráragadt a kész szóra ("why it" + "doesn't" → "itdoesn't"),
   megismételte a már leírt szöveget, vagy szó közepén szakadt meg.

Futtatás:
    python tests/test_overlay_target.py

API és UIA nélkül fut. Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


# -- 2. hiba: szövegjóslás -----------------------------------------------------------
def test_strip_echo() -> None:
    print("Az ismételt szövegvég levágása (strip_echo)")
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
    check("nem ismétli a szöveg végét: None", completer.strip_echo("tell me why it", "doesn't work") is None)
    check("üres válasz: None", completer.strip_echo("tell me why it", "") is None)
    check("kész szóra nem talál ki toldalékot, ha az nem félszó",
          completer.strip_echo("highlight the action ", "actions for each") is None)


def _fake(text: str, stop: str = "end_turn"):
    calls = []

    def fake(model, system, user, max_tokens, schema=None, effort=None, timeout=None, kind=""):
        calls.append({"max_tokens": max_tokens, "kind": kind})
        return text, stop
    fake.calls = calls
    return fake


def test_llm_complete() -> None:
    print("AI-folytatás (llm_complete, hamis modellválasszal)")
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
        check(f"max_tokens = {completer.COMPLETE_MAX_TOKENS}, hívástípus: complete",
              fake.calls[-1] == {"max_tokens": completer.COMPLETE_MAX_TOKENS, "kind": "complete"})
        check("a rendszerprompt kéri az utolsó szó ismétlését", "LAST WORD" in completer.COMPLETE_SYSTEM)
    finally:
        analyzer._ask_full = orig


# -- 1. és 4. hiba: célpont ---------------------------------------------------------
class FakeCtrl(SimpleNamespace):
    """Hamis UIA-elem: típus, osztály, rect, szülő."""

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
    print("Célpont: a fókuszban lévő chat, a mező helyén látható tartalom")
    real_user32, real_auto = tracker.user32, tracker.auto
    try:
        a = FakeCtrl("messageInput_cKsPxg", rect=(78, 957, 756, 997))          # oldalsáv
        b = FakeCtrl("messageInput_cKsPxg", rect=(743, 1025, 1422, 1065))      # szerkesztőfül
        T = tracker.ClaudeTracker
        _patch(HWND, focused=b)
        check("a fókuszban lévő Claude-mező lesz az aktív chat", T._focused_input(HWND, CODE) is b)
        _patch(HWND, focused=FakeCtrl("monaco-editor", ctype="EditControl"))
        check("fókusz egy kódszerkesztőn: nincs váltás", T._focused_input(HWND, CODE) is None)
        _patch(HWND, focused=FakeCtrl("messageInput_x", ctype="ButtonControl"))
        check("nem szerkesztőmező: nincs váltás", T._focused_input(HWND, CODE) is None)
        _patch(999, focused=b)
        check("más ablak van előtérben (pl. a saját panelünk): nincs váltás",
              T._focused_input(HWND, CODE) is None)
        _patch(HWND, focused=None)
        check("nincs fókuszban lévő elem: nincs váltás", T._focused_input(HWND, CODE) is None)

        para = FakeCtrl("", ctype="TextControl", parent=a)
        _patch(HWND, at_point=para)
        check("a mező helyén maga a mező (bekezdésen át): érvényes", T._input_at(a, HWND, CODE) is a)
        _patch(HWND, at_point=b)
        check("a régi helyen egy MÁSIK chat mezője: arra kell váltani", T._input_at(a, HWND, CODE) is b)
        other = FakeCtrl("view-lines", ctype="GroupControl",
                         parent=FakeCtrl("editor", ctype="PaneControl"))
        _patch(HWND, at_point=other)
        check("a régi helyen más tartalom (rejtett fül): False", T._input_at(a, HWND, CODE) is False)
        _patch(HWND, at_point=para, root=555)
        check("a saját panelünk vagy más ablak takarja: nem dönthető el (None)",
              T._input_at(a, HWND, CODE) is None)
        _patch(HWND, at_point=None)
        check("nincs elem a ponton: None", T._input_at(a, HWND, CODE) is None)
        check("0 méretű (eltűnt) elem: False", T._input_at(FakeCtrl("messageInput_x"), HWND, CODE) is False)
    finally:
        tracker.user32, tracker.auto = real_user32, real_auto


def main() -> int:
    test_strip_echo()
    test_llm_complete()
    test_target()
    print()
    if FAILS:
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
