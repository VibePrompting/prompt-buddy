"""Reading the chat app's own input field and replacing text in it (the "Ghost only" appearance), offline.

Fake UI Automation elements and a fake keyboard; no window is touched.
Run:
    python tests/test_fieldreader.py
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fieldreader as fr  # noqa: E402
import tracker  # noqa: E402

FAILS: list[str] = []
CODE = "Claude Code (VS Code)"
DESK = "Claude desktop"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeRange:
    """`shift`: what Chromium does across paragraphs: the range found starts too late."""
    def __init__(self, field, start, end, shift=0):
        self.f, self.s, self.e, self.shift = field, start, end, shift

    def GetText(self, _n):
        return self.f.text[self.s:self.e]

    def FindText(self, needle, _back, _case):
        i = self.f.text.find(needle, self.s, self.e)
        return None if i < 0 else FakeRange(self.f, i + self.shift, i + self.shift + len(needle))

    def Select(self, waitTime=0):
        self.f.sel = self
        return True


class FakeField:
    ProcessId = 7

    def __init__(self, text, shift=0, classes=()):
        self.text, self.shift, self.sel = text, shift, None
        self.paras = []
        pos = 0
        for line in text.split("\n"):
            self.paras.append((pos, pos + len(line)))
            pos += len(line) + 1
        self.kids = [SimpleNamespace(ControlTypeName="TextControl", ClassName=c, span=s, GetChildren=lambda: [])
                     for s, c in zip(self.paras, list(classes) + [""] * len(self.paras))]

    def GetValuePattern(self):
        return SimpleNamespace(Value=self.text)

    def GetTextPattern(self):
        return SimpleNamespace(
            DocumentRange=FakeRange(self, 0, len(self.text), self.shift),
            RangeFromChild=lambda c: FakeRange(self, *c.span),
            GetSelection=lambda: [self.sel] if self.sel else [])

    def GetChildren(self):
        return self.kids

    def SetFocus(self):
        pass


def test_clean() -> None:
    print("Cleaning the value")
    check("a lone line break is empty", fr.clean("\n", DESK) == "")
    check("the trailing line break goes", fr.clean("one\ntwo\n", DESK) == "one\ntwo")
    check("non-breaking spaces become spaces", fr.clean("a\xa0b", DESK) == "a b")
    for p in ("Queue another message…", "Listening…", "Ask Claude", "Ask Claude to edit…",
              "ctrl esc to focus or unfocus Claude", "Alt+K to mention selection",
              "Alt+K to attach selected text", "Describe something to build, change, or fix",
              "Or describe something to build, change, or fix"):
        check(f"Claude Code placeholder: {p!r}", fr.clean(p, CODE) == "")
        check("  … is text elsewhere", fr.clean(p, DESK) == p)
    check("a real prompt that starts like one stays",
          fr.clean("Ask Claude to edit the config", CODE) == "Ask Claude to edit the config")
    check("unreadable: None", fr.read(object(), DESK) is None)
    check("read cleans", fr.read(FakeField("hello\n"), DESK) == "hello")


def test_select() -> None:
    print("Selecting a part")
    f = FakeField("one two\nthree")
    check("found in the document", fr.select_part(f, "two") and f.sel.GetText(-1) == "two")
    f = FakeField("one\ntwo three\nfour", shift=1)
    check("a shifted range is not trusted, the paragraph is tried",
          fr.select_part(f, "three") and f.sel.GetText(-1) == "three")
    check("a part over two paragraphs with a shifted range: refused",
          not fr.select_part(FakeField("one\ntwo\nfour", shift=1), "two\nfour"))
    check("missing text: refused", not fr.select_part(f, "nope"))
    check("a mention counts as a chip", fr.has_chip(FakeField("a\nb", classes=("", "mention x"))))
    check("plain text has no chip", not fr.has_chip(FakeField("a\nb")))


def _tracker(field, monkey_keys, clip, fg=7):
    tr = tracker.ClaudeTracker.__new__(tracker.ClaudeTracker)
    tracker.key_combo = lambda *k: monkey_keys.append(k)
    tracker.clipboard_get_text = lambda: clip[0]
    tracker.clipboard_set_text = lambda s: clip.__setitem__(0, s)
    tracker.time = SimpleNamespace(sleep=lambda _s: None, time=tracker.time.time, perf_counter=tracker.time.perf_counter)
    tracker._pid_of = lambda _h: fg
    return tr


def test_replace() -> None:
    print("Replacing in the field")
    from winutil import VK_A, VK_CONTROL, VK_END, VK_HOME, VK_RETURN, VK_V
    win = SimpleNamespace(ProcessId=7, SetActive=lambda: None)
    paste = (VK_CONTROL, VK_V)

    def run(field, job, fg=7):
        keys, clip = [], ["mine"]
        tr = _tracker(field, keys, clip, fg)
        ok, msg, after = tr._replace(win, field, DESK, job)
        return ok, msg, after, keys, clip[0]

    ok, msg, _a, keys, clip = run(FakeField("new text"), fr.Replace("old text", "all", "x"))
    check("the field changed: nothing is typed", not ok and not keys and clip == "mine", msg)
    ok, msg, _a, keys, clip = run(FakeField("see\n@f", classes=("", "mention")), fr.Replace("see\n@f", "all", "x"))
    check("a chip would be lost: only copied", not ok and not keys and clip == "x", msg)
    ok, _m, after, keys, clip = run(FakeField("abc"), fr.Replace("abc", "all", "x"))
    check("all: select all, paste, clipboard restored, the field read again",
          ok and keys == [(VK_CONTROL, VK_A), paste] and clip == "mine" and after == "abc")
    ok, _m, _a, keys, _c = run(FakeField("abc def"), fr.Replace("abc def", "replace", "x", "def"))
    check("replace: only the paste", ok and keys == [paste])
    ok, _m, _a, keys, clip = run(FakeField("abc\ndef\ng", shift=1), fr.Replace("abc\ndef\ng", "replace", "x", "def\ng"))
    check("replace: not selectable: only copied", not ok and not keys and clip == "x")
    _o, _m, _a, keys, _c = run(FakeField("abc"), fr.Replace("abc", "append", " x"))
    check("append: at the end", keys == [(VK_CONTROL, VK_END), paste])
    _o, _m, _a, keys, _c = run(FakeField("abc"), fr.Replace("abc", "prepend", "x "))
    check("prepend: at the start", keys == [(VK_CONTROL, VK_HOME), paste])
    ok, _m, _a, keys, clip = run(FakeField("abc"), fr.Replace("abc", "all", "x"), fg=99)
    check("another app in the foreground: nothing is typed", not ok and not keys and clip == "mine")

    keys, clip = [], ["mine"]
    tr = _tracker(FakeField(""), keys, clip)
    ok, _m = tr._deliver(win, FakeField(""), "hi", True)
    check("the old hand-over is unchanged", ok and keys == [(VK_CONTROL, VK_A), paste, (VK_RETURN,)] and clip == ["mine"])


if __name__ == "__main__":
    test_clean()
    test_select()
    test_replace()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    sys.exit(1 if FAILS else 0)
