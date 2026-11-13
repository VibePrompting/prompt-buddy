"""ÉLŐ ellenőrzés (kézzel indítandó): a tracker a VS Code-ban mindig az aktív Claude-chat mezőjét
követi, több Claude Code chat (szerkesztőfülek, oldalsáv) esetén is (2026-10-31-i 1. és 4. hiba).

Előfeltétel: a VS Code legyen előtérben (innen, a VS Code termináljából indítva az), és
legyen nyitva legalább két Claude Code chat: két szerkesztőfül ugyanabban a csoportban, és/vagy
az oldalsávban egy további.

Futtatás (a VS Code termináljából):
    python tests/live_tracker_tabs.py

Mit csinál: elindítja a valódi ClaudeTrackert, majd UI Automationnel (1) sorban mindegyik
látható Claude-mezőre fókuszál, (2) a szerkesztőcsoportban átvált egy másik Claude-fülre;
mindegyik után ellenőrzi, hogy a tracker állapotában a mező helye az aktív chat dobozáé.
A végén visszaállítja az eredeti fület és fókuszt. Üzenetet nem küld, szöveget nem ír.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba, 2 = az előfeltétel nem teljesül.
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def expected(c, target) -> tuple | None:
    return T._box_rect(c, T._composer_box_ctrl(c, target))


def main() -> int:
    _app = QCoreApplication.instance() or QCoreApplication([])
    hwnd = tracker.user32.GetForegroundWindow()
    target = tracker.target_for(hwnd)
    if target is None or not target.name.startswith("Claude Code"):
        print("Előfeltétel: a VS Code legyen előtérben (indítsd a VS Code termináljából).")
        return 2
    states: list = []
    trk = tracker.ClaudeTracker(os.getpid())
    state_of = trk._state           # minden ciklus állapota (a changed jelzés eseményhurkot kérne)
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
        print(f"Látható Claude Code mezők: {len(inputs)}")
        for c in inputs:
            print("  ", c.BoundingRectangle)
        # fülcsoportok a közös szülő szerint; a tevékenységsáv (Explorer, Search…) kimarad
        groups: dict[tuple, list] = {}
        for c, _d in auto.WalkControl(win, maxDepth=30):
            if c.ControlTypeName == "TabItemControl" and c.GetPattern(auto.PatternId.SelectionItemPattern):
                groups.setdefault(tuple(c.GetParentControl().GetRuntimeId()), []).append(c)
        groups = {k: v for k, v in groups.items() if not any("(Ctrl+" in c.Name for c in v)}
        tabs = [(k, c) for k, v in groups.items() for c in v]
        selected = {k: c for k, c in tabs if c.GetSelectionItemPattern().IsSelected}
        try:
            print("1) Fókuszváltás a chatek között (mintha a felhasználó másik chatbe kattintana)")
            for c in inputs:
                c.SetFocus()
                want = expected(c, target)
                ok = wait_input(want)
                check(f"a panel helye a fókuszban lévő chat doboza: {want}", ok,
                      f"tracker: {states[-1].input if states else None}")
            print("2) Fülváltás a szerkesztőcsoportban (a régi fül eleme a régi helyét adná)")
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
                    selected[group].GetSelectionItemPattern().Select()   # nem Claude-fül: vissza
                    time.sleep(1.0)
                    continue
                want = expected(f, target)
                print(f"   átváltva: {c.Name!r}; a régi elem most is ezt adja: "
                      f"{expected(stale, target) if stale_rect else '—'}")
                check(f"a panel az új fül dobozához ugrik: {want}", wait_input(want),
                      f"tracker: {states[-1].input if states else None}")
                check("nem a régi (rejtett) fül eleméhez tartozik",
                      not (stale_rect and states and states[-1].input == stale_rect and stale_rect != want))
                switched = True
                break
            if not switched:
                print("   (nem volt másik Claude-fül ugyanabban a csoportban: ez a lépés kimaradt)")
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
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
