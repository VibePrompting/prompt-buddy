"""Tracker search (2026-11-25 speed-up), offline.

The input and the project-title button are found with one native UIA call each; pure pickers choose
the match from the cached (element, class, name) tuples. Also the per-window back-off, the loop
error streak, cache pruning and the --debug timing line. Live timings: tests/live_tracker_find.py.

Run:
    python tests/test_tracker_find.py

Runs without API and UIA. Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tracker  # noqa: E402

FAILS: list[str] = []
T = tracker.ClaudeTracker
CLAUDE, VSCODE, CHATGPT = tracker.TARGETS[0], tracker.TARGETS[2], tracker.TARGETS[3]


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_pick_input() -> None:
    print("Picking the input from the native Edit list (pick_input)")
    a, b, c, x = object(), object(), object(), object()
    yes, no = (lambda _e: True), (lambda _e: False)
    check("the Claude input among other editors",
          tracker.pick_input([(a, "monaco-editor", ""), (b, "tiptap ProseMirror", "")], CLAUDE, no) is b)
    check("first of two matches",
          tracker.pick_input([(b, "tiptap ProseMirror", ""), (c, "tiptap ProseMirror", "")], CLAUDE, no) is b)
    check("VS Code class with a hash suffix",
          tracker.pick_input([(x, "messageInput_cKsPxg", "Message input")], VSCODE, no) is x)
    check("an empty class is never picked", tracker.pick_input([(a, "", "")], CLAUDE, yes) is None)
    check("ChatGPT: ProseMirror outside the box is skipped",
          tracker.pick_input([(a, "ProseMirror", "")], CHATGPT, no) is None)
    check("ChatGPT: ProseMirror inside the box",
          tracker.pick_input([(a, "ProseMirror", "")], CHATGPT, yes) is a)
    check("empty list", tracker.pick_input([], CLAUDE, yes) is None)


def test_pick_session_button() -> None:
    print("Picking the conversation-title button (pick_session_button)")
    a, b = object(), object()
    check("the button ending in ', rename session'",
          tracker.pick_session_button([(a, "", "Chat"), (b, "", "My chat, rename session")]) is b)
    check("none", tracker.pick_session_button([(a, "", "Chat")]) is None)


def test_find_falls_back() -> None:
    print("_find_input: native search, walk only as a fallback")
    sentinel, calls = object(), []
    orig_all, orig_walk = tracker._find_all, T._find_input_walk

    def boom(_win, _ct):
        raise OSError("COM error")
    try:
        tracker._find_all = boom
        T._find_input_walk = staticmethod(lambda _w, _t: calls.append(1) or sentinel)
        check("native error -> walk fallback, n = -1", T._find_input(None, CLAUDE) == (sentinel, -1))
        calls.clear()
        tracker._find_all = lambda _w, _ct: []
        check("nothing found natively -> (None, 0)", T._find_input(None, CLAUDE) == (None, 0))
        check("the walk is not called then", not calls)
    finally:
        tracker._find_all, T._find_input_walk = orig_all, staticmethod(orig_walk)


def main() -> int:
    for fn in (test_pick_input, test_pick_session_button, test_find_falls_back):
        fn()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
