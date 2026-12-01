"""LIVE check (start by hand): the native input search against the old element-by-element walk, on
every open AI window (2026-11-25 speed-up). Only reads the UIA tree: types nothing, sends nothing.

Run (with your usual AI windows open; minimised windows are skipped):
    python tests/live_tracker_find.py

Prints per window: surface, title, old and new search time, and whether both found the same input.
Also lists every browser window title that contains "Claude" (to check the claude.ai title rule).
Exit code: 0 = new search fast enough and same result everywhere, 1 = a check failed,
2 = no supported window found.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uiautomation as auto  # noqa: E402

import tracker  # noqa: E402

LIMIT_S = {"Claude Code (VS Code)": 1.0}   # every other surface: DEFAULT_LIMIT_S
DEFAULT_LIMIT_S = 0.3

user32 = ctypes.WinDLL("user32")
ENUM = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)


def windows() -> list[int]:
    out: list[int] = []
    user32.EnumWindows(ENUM(lambda h, _l: (out.append(h) if user32.IsWindowVisible(h)
                                           and not user32.IsIconic(h) else None) or True), 0)
    return out


def main() -> int:
    fails: list[str] = []
    seen = 0
    with auto.UIAutomationInitializerInThread():
        for h in windows():
            title = tracker._title_of(h)
            name = tracker._proc_name(tracker._pid_of(h))
            if name in tracker.BROWSERS and "Claude" in title:
                print(f"browser title: {title!r}")
            t = tracker.target_for(h)
            if t is None:
                continue
            seen += 1
            win = auto.ControlFromHandle(h)
            t0 = time.perf_counter()
            old = tracker.ClaudeTracker._find_input_walk(win, t)
            t_old = time.perf_counter() - t0
            t0 = time.perf_counter()
            new, n = tracker.ClaudeTracker._find_input(win, t)
            t_new = time.perf_counter() - t0
            same = (old is None and new is None) or (
                old is not None and new is not None and auto.ControlsAreSame(old, new))
            limit = LIMIT_S.get(t.name, DEFAULT_LIMIT_S)
            ok = same and t_new < limit
            print(f"[{'OK' if ok else 'FAIL'}] {t.name}: old {t_old:.2f}s, new {t_new:.2f}s "
                  f"(limit {limit}s), edits={n}, found={new is not None}, same={same}  {title[:50]!r}")
            if not ok:
                fails.append(t.name)
    if not seen:
        print("No supported window is open.")
        return 2
    print()
    print(f"{len(fails)} FAILED: " + "; ".join(fails) if fails else "ALL OK")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
