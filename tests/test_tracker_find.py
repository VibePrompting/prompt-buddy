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


def test_backoff_steps() -> None:
    print("Back-off: 3 -> 6 -> 12 -> ... at most 60 s per window")
    b, h = tracker.Backoff(), 7
    check("a new window is due", b.due(h, 0.0))
    b.failed(h, 0.0)
    check("not due at 2.9 s", not b.due(h, 2.9))
    check("due at 3.0 s", b.due(h, 3.0))
    b.failed(h, 3.0)
    check("second gap is 6 s", not b.due(h, 8.9) and b.due(h, 9.0))
    t = 9.0
    for _ in range(6):
        b.failed(h, t)
        t += 1000.0
    b.failed(h, 0.0)
    check("capped at 60 s", not b.due(h, 59.9) and b.due(h, 60.0))
    b.succeeded(h)
    check("after a success: due at once", b.due(h, 0.0))


def test_backoff_foreground() -> None:
    print("Back-off: coming to the foreground gives one immediate attempt")
    b, h = tracker.Backoff(), 7
    for i in range(6):
        b.failed(h, float(i))
    b.foreground(h, 100.0)
    check("due right away", b.due(h, 100.0))
    b.failed(h, 100.0)
    check("the failure count is kept (60 s, not 3 s)", not b.due(h, 103.0) and b.due(h, 160.0))


def test_backoff_soon() -> None:
    print("Back-off: soon()")
    b, h = tracker.Backoff(), 7
    b.failed(h, 0.0)
    b.soon(h, 50.0, 2.0)
    check("not due at 51.9", not b.due(h, 51.9))
    check("due at 52", b.due(h, 52.0))


def test_backoff_prune() -> None:
    print("Back-off: closed windows are forgotten")
    b = tracker.Backoff()
    b.failed(1, 0.0)
    b.failed(2, 0.0)
    b.prune(lambda h: h == 1)
    check("the live window keeps its wait", not b.due(1, 1.0))
    check("the closed window is unknown again", b.due(2, 1.0))


def test_back_to_foreground() -> None:
    print("The tracked window coming back (or a tab switch in it) earns an immediate attempt")
    f = tracker.back_to_foreground
    check("back from another app", f(5, 5, 9, "ChatGPT - Chrome", "ChatGPT - Chrome"))
    check("tab switch in the same window (title changed)", f(5, 5, 5, "ChatGPT - Chrome", "News - Chrome"))
    check("still in the foreground, nothing changed", not f(5, 5, 5, "ChatGPT - Chrome", "ChatGPT - Chrome"))
    check("another window in the foreground", not f(9, 5, 5, "x", "y"))


def test_on_loop_error() -> None:
    print("Loop errors: only the 3rd in a row resets everything")
    check("1st", tracker.on_loop_error(0) == (1, False))
    check("2nd", tracker.on_loop_error(1) == (2, False))
    check("3rd: full reset, streak restarts", tracker.on_loop_error(2) == (0, True))


def test_prune_found() -> None:
    print("The found-input cache forgets closed windows")
    x, y = object(), object()
    found = {1: x, 2: y}
    tracker.prune_found(found, {1}.__contains__)
    check("only the live window stays", found == {1: x})


def test_find_log_line() -> None:
    print("The --debug timing line")
    check("format", tracker.find_log_line("Claude desktop", 0.0812, True, 3)
          == "[find] Claude desktop: 0.08s found=True edits=3")
    check("fallback shows edits=-1", tracker.find_log_line("claude.ai", 1.5, False, -1)
          == "[find] claude.ai: 1.50s found=False edits=-1")
    check("the box is measured every 0.2 s", tracker.MEASURE_S == 0.2)


def main() -> int:
    for fn in (test_pick_input, test_pick_session_button, test_find_falls_back, test_backoff_steps,
               test_backoff_foreground, test_backoff_soon, test_backoff_prune, test_back_to_foreground, test_on_loop_error,
               test_prune_found, test_find_log_line):
        fn()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
