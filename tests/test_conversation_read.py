"""Reading the end of the conversation near the input box (tracker.read_conversation).

Run:
    python tests/test_conversation_read.py

Fake UI Automation elements (type, name, rect, parent, children) stand in for the apps' trees.
No window, no API calls. Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uiautomation as auto  # noqa: E402

import nextprompt  # noqa: E402
import tracker  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class R:
    def __init__(self, left, top, right, bottom):
        self.left, self.top, self.right, self.bottom = left, top, right, bottom


class El:
    """Fake UIA element."""

    def __init__(self, ctype: str, name: str = "", rect=(0, 0, 0, 0), cls: str = "", parent=None,
                 broken: bool = False) -> None:
        self.ControlTypeName, self.Name, self.ClassName = ctype, name, cls
        self._rect, self._parent, self._children, self._broken = R(*rect), parent, [], broken
        if parent is not None:
            parent._children.append(self)

    @property
    def BoundingRectangle(self):
        if self._broken:
            raise RuntimeError("element gone")
        return self._rect

    def GetParentControl(self):
        return self._parent

    @property
    def Element(self):
        return Raw(self)


class Arr:
    def __init__(self, items: list) -> None:
        self._items = items
        self.Length = len(items)

    def GetElement(self, i: int):
        return self._items[i]


class Raw:
    """Fake raw UIA element with cached properties (what FindAllBuildCache returns)."""

    def __init__(self, el: El) -> None:
        self._el = el
        self.CachedName = el.Name
        self.CachedControlType = getattr(auto.ControlType, el.ControlTypeName)

    @property
    def CachedBoundingRectangle(self):
        return self._el.BoundingRectangle

    def FindAllBuildCache(self, scope: int, _cond, _req):
        QUERIES.append(scope)
        if scope == 2:                                    # children
            return Arr([Raw(c) for c in self._el._children])
        out: list[Raw] = []                               # descendants that have a name

        def walk(e: El) -> None:
            for c in e._children:
                if c.Name:
                    out.append(Raw(c))
                walk(c)
        walk(self._el)
        return Arr(out)


QUERIES: list[int] = []


def target(name: str) -> tracker.Target:
    return next(t for t in tracker.TARGETS if t.name == name)


def tree(conv_class: str = "scrollContainer-x"):
    """window > conversation container > (messages…, composer box > input)."""
    win = El("WindowControl", "App", (0, 0, 2000, 1200))
    conv = El("GroupControl", "Conversation", (300, 0, 2000, 1200), conv_class, win)
    side = El("TextControl", "Old chat in the sidebar", (10, 400, 250, 420), "", conv)
    msgs = El("GroupControl", "", (700, 100, 1500, 950), "", conv)
    box = El("GroupControl", "", (700, 1000, 1500, 1150), "ComposerLayoutBody-a", conv)
    inp = El("EditControl", "Ask", (720, 1010, 1480, 1060), "ProseMirror", box)
    El("ButtonControl", "Send", (1440, 1080, 1480, 1110), "", box)
    El("TextControl", "below the input", (720, 1100, 900, 1120), "", box)
    return win, conv, side, msgs, box, inp


def test_read() -> None:
    print("Reading")
    t = target("ChatGPT desktop")
    _w, _c, _s, msgs, _b, inp = tree()
    El("TextControl", "Second paragraph", (720, 400, 1400, 420), "", msgs)
    El("TextControl", "You said: fix the zip", (900, 150, 1400, 170), "", msgs)
    El("TextControl", "Third, last line", (720, 900, 1400, 920), "", msgs)
    res = tracker.read_conversation(inp, t)
    check("texts above the input, top to bottom",
          res is not None and res[0] == "You said: fix the zip\nSecond paragraph\nThird, last line",
          repr(res))
    check("the sidebar is skipped", res is not None and "sidebar" not in res[0])
    check("texts below the input are skipped", res is not None and "below the input" not in res[0])
    check("not busy", res is not None and res[1] is False)

    _w, _c, _s, msgs, _b, inp = tree()
    El("TextControl", "a" * 12000 + "THE-END", (720, 500, 1400, 520), "", msgs)
    res = tracker.read_conversation(inp, t)
    check("the tail keeps the END", res is not None and res[0].endswith("THE-END")
          and len(res[0]) == nextprompt.TAIL_CHARS, str(len(res[0]) if res else None))


def test_long_chat() -> None:
    print("A long chat costs about as much as a short one")
    _w, _c, _s, msgs, _b, inp = tree()
    for i in range(300):
        m = El("GroupControl", "", (720, 100 + i, 1400, 101 + i), "", msgs)
        El("TextControl", f"message {i:03} " + "z" * 60, (720, 100 + i, 1400, 101 + i), "", m)
    QUERIES.clear()
    res = tracker.read_conversation(inp, target("ChatGPT desktop"))
    check("the last message is read", res is not None and "message 299" in res[0])
    check("old messages are not queried", len(QUERIES) < 200 and res is not None
          and "message 000" not in res[0], f"{len(QUERIES)} queries")


def test_claude_layout() -> None:
    print("Claude desktop's layout (2026-11-19 probe)")
    _w, conv, _s, msgs, _b, inp = tree("epitaxy-chat-panel")
    El("TextControl", "the last answer", (720, 800, 1400, 820), "", msgs)
    for _ in range(40):                                   # many invisible (zero-size) items
        El("GroupControl", "", (0, 0, 0, 0), "", conv)
    panel = El("GroupControl", "Session details", (1601, 36, 1900, 900), "", conv)
    El("TextControl", "7% used", (1601, 180, 1700, 200), "", panel)
    El("TextControl", "the last answer", (720, 800, 1400, 820), "", msgs)   # a nested twin
    QUERIES.clear()
    res = tracker.read_conversation(inp, target("Claude desktop"))
    check("the answer is found behind many invisible items", res is not None and "the last answer" in res[0],
          repr(res))
    check("invisible items cost no queries", len(QUERIES) < 20, f"{len(QUERIES)} queries")
    check("the side panel right of the input is skipped", res is not None and "7% used" not in res[0])
    check("a text repeated at the same place is kept once",
          res is not None and res[0].count("the last answer") == 1, repr(res))


def test_busy() -> None:
    print("Still answering")
    _w, _c, _s, msgs, box, inp = tree("chatContainer_x")
    El("TextControl", "partial answer", (720, 500, 1400, 520), "", msgs)
    El("TextControl", "Claude is working", (720, 960, 900, 980), "", msgs)
    res = tracker.read_conversation(inp, target("Claude Code (VS Code)"))
    check("Claude Code: 'Claude is working' means busy", res is not None and res[1] is True, repr(res))
    _w, _c, _s, msgs, box, inp = tree()
    El("TextControl", "partial answer", (720, 500, 1400, 520), "", msgs)
    El("ButtonControl", "Leállítás", (1440, 1080, 1480, 1110), "", box)
    res = tracker.read_conversation(inp, target("chatgpt.com"))
    check("ChatGPT: the stop button means busy", res is not None and res[1] is True, repr(res))


def test_errors() -> None:
    print("Errors")
    _w, _c, _s, msgs, _b, inp = tree()
    El("TextControl", "fine", (720, 500, 1400, 520), "", msgs)
    El("TextControl", "gone", (0, 0, 0, 0), "", msgs, broken=True)
    check("a UIA error gives None", tracker.read_conversation(inp, target("ChatGPT desktop")) is None)
    _w, _c, _s, _m, _b, inp = tree()
    check("nothing above the input gives None", tracker.read_conversation(inp, target("ChatGPT desktop")) is None)


def test_targets() -> None:
    print("Every surface has its reading settings")
    for t in tracker.TARGETS:
        check(f"{t.name}: scope set", bool(t.conv_class) or t.conv_up > 0)
    check("VS Code busy sign", "Claude is working" in target("Claude Code (VS Code)").busy_names)
    check("ChatGPT busy sign", "Leállítás" in target("ChatGPT desktop").busy_names
          and "Leállítás" in target("chatgpt.com").busy_names)
    check("the tracker can switch reading on and off", hasattr(tracker.ClaudeTracker, "set_reading")
          and hasattr(tracker.ClaudeTracker, "conversation"))


def main() -> int:
    test_read()
    test_long_chat()
    test_claude_layout()
    test_busy()
    test_errors()
    test_targets()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
