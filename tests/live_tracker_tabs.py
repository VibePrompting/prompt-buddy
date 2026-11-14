"""LIVE check (to be started by hand): in VS Code the tracker always follows the active Claude
chat's input, also with several Claude Code chats (editor tabs, side bar) (bugs 1 and 4 of 2026-10-31).

Prerequisite: VS Code must be in the foreground (it is when started from VS Code's terminal), and
at least two Claude Code chats must be open: two editor tabs in the same group, and/or
one more in the side bar.

Run (from VS Code's terminal):
    python tests/live_tracker_tabs.py

What it does: starts the real ClaudeTracker, then with UI Automation (1) focuses every visible
Claude input in turn, (2) switches to another Claude tab in the editor group; after each it
checks that the input position in the tracker's state is the active chat's box.
At the end it restores the original tab and focus. It sends no message and types no text.
Exit code: 0 = all checks passed, 1 = at least one failed, 2 = the prerequisite is not met.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uiautomation as auto  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

import tracker  # noqa: E402

FAILS: list[str] = []
T = tracker.ClaudeTracker


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def expected(c, target) -> tuple | None:
    return T._box_rect(c, T._composer_box_ctrl(c, target))


def main() -> int:
    _app = QCoreApplication.instance() or QCoreApplication([])
    hwnd = tracker.user32.GetForegroundWindow()
    target = tracker.target_for(hwnd)
    if target is None or not target.name.startswith("Claude Code"):
        print("Prerequisite: VS Code must be in the foreground (start it from VS Code's terminal).")
        return 2
    states: list = []
    trk = tracker.ClaudeTracker(os.getpid())
    state_of = trk._state           # state of every cycle (the changed signal would need an event loop)
    trk._state = lambda h, r, t: states.append(s := state_of(h, r, t)) or s
    trk.start()

    def wait_input(rect, timeout=4.0):
        end = time.time() + timeout
        while time.time() < end:
            if states and states[-1].input == rect:
                return True
            time.sleep(0.1)
        return False

    with auto.UIAutomationInitializerInThread():
        win = auto.ControlFromHandle(hwnd)
        orig_focus = auto.GetFocusedControl()
        inputs = [c for c, _d in auto.WalkControl(win, maxDepth=target.search_depth)
                  if T._is_input(c, target) and expected(c, target)]
        print(f"Visible Claude Code inputs: {len(inputs)}")
        for c in inputs:
            print("  ", c.BoundingRectangle)
        # tab groups by their shared parent; the activity bar (Explorer, Search…) is left out
        groups: dict[tuple, list] = {}
        for c, _d in auto.WalkControl(win, maxDepth=30):
            if c.ControlTypeName == "TabItemControl" and c.GetPattern(auto.PatternId.SelectionItemPattern):
                groups.setdefault(tuple(c.GetParentControl().GetRuntimeId()), []).append(c)
        groups = {k: v for k, v in groups.items() if not any("(Ctrl+" in c.Name for c in v)}
        tabs = [(k, c) for k, v in groups.items() for c in v]
        selected = {k: c for k, c in tabs if c.GetSelectionItemPattern().IsSelected}
        try:
            print("1) Switching focus between chats (as if the user clicked into another chat)")
            for c in inputs:
                c.SetFocus()
                want = expected(c, target)
                ok = wait_input(want)
                check(f"the panel's position is the focused chat's box: {want}", ok,
                      f"tracker: {states[-1].input if states else None}")
            print("2) Switching tabs in the editor group (the old tab's element would give its old position)")
            switched = False
            for group, c in tabs:
                if c.GetSelectionItemPattern().IsSelected or group not in selected:
                    continue
                stale = auto.GetFocusedControl()
                stale_rect = expected(stale, target) if T._is_input(stale, target) else None
                c.GetSelectionItemPattern().Select()
                time.sleep(2.0)
                f = auto.GetFocusedControl()
                if not T._is_input(f, target):
                    selected[group].GetSelectionItemPattern().Select()   # not a Claude tab: back
                    time.sleep(1.0)
                    continue
                want = expected(f, target)
                print(f"   switched to: {c.Name!r}; the old element now gives: "
                      f"{expected(stale, target) if stale_rect else '—'}")
                check(f"the panel jumps to the new tab's box: {want}", wait_input(want),
                      f"tracker: {states[-1].input if states else None}")
                check("does not belong to the old (hidden) tab's element",
                      not (stale_rect and states and states[-1].input == stale_rect and stale_rect != want))
                switched = True
                break
            if not switched:
                print("   (there was no other Claude tab in the same group: this step was skipped)")
        finally:
            for c in selected.values():
                try:
                    c.GetSelectionItemPattern().Select()
                except Exception:
                    pass
            time.sleep(1.0)
            try:
                orig_focus.SetFocus()
            except Exception:
                pass
    trk.stop()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
