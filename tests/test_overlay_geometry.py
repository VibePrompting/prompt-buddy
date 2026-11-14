"""Overlay geometry: the panel's size at first show, and the outline's position.

Run:
    python tests/test_overlay_geometry.py

No API calls; the panel is built without a screen (offscreen), with a temporary settings file.
Exit code: 0 = all checks passed, 1 = at least one failed.

Bug 1 (2026-10-16): at first show the panel was too tall (e.g. 359 px instead of the correct
   229 px) and only became right after the first keystroke. Root cause: cover() measured before
   showing, with the stale size cache of never-seen child items, and afterwards only a content
   change re-measured.
Bug 2 (2026-10-16): the outline used GetWindowRect, which includes the invisible resize
   border; for a maximised window the glow fell entirely off screen.
"""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_geom_"))
config.CFG_DIR = TMP / "cfg"                     # the real config.json is left untouched
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402
import glass  # noqa: E402
import i18n  # noqa: E402
import tracker  # noqa: E402

FAILS: list[str] = []
QAPP = QApplication.instance() or QApplication([])
PENDING = {"id": "x", "final_text": "Kezdd el a 0. lépéssel az általad javasolt tervből, "
                                    "és haladj a lépések szerint."}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def settle() -> None:
    for _ in range(5):
        QAPP.processEvents()


def test_first_show() -> None:
    print("Panel size at first show (without typing)")
    for lang_code in ("hu", "en"):
        i18n.set_language(lang_code)
        for pending in (False, True):
            for box_w, box_h in ((690, 110), (690, 60), (520, 140)):
                cfg = config.load()
                cfg.update({"mode": "offline", "complete_mode": "off"})
                p = app.InputPanel(lambda *_a: None, cfg)
                bottom = 900                           # bottom edge of Claude's box (logical px)

                def place(p=p):                        # like Controller.apply
                    p.cover(box_w, box_h)
                    p.move(100 - app.PANEL_PAD, bottom + app.PANEL_PAD - p.height())
                p.resized.connect(place)
                if pending:
                    p.set_pending(PENDING)
                settle()                               # the Controller also yields to the event loop
                place()
                p.open()
                settle()
                first, first_bottom = p.height(), p.geometry().bottom()
                p.edit.insertPlainText("a")            # the old workaround: one letter
                settle()
                typed = p.height()
                label = (f"{lang_code}, {'visszajelzés-sorral' if pending else 'anélkül'}, "
                         f"doboz {box_w}×{box_h}")
                check(f"{label}: first show = the height after one letter",
                      first == typed, f"{first} px vs {typed} px")
                check(f"{label}: the bottom edge at the box's bottom",
                      first_bottom == bottom + app.PANEL_PAD - 1, f"bottom edge {first_bottom}")
                p.hide()
                p.deleteLater()
                settle()
    i18n.set_language("hu")


def test_reopen() -> None:
    print("Reopening (several shows in a row)")
    cfg = config.load()
    cfg.update({"mode": "offline", "complete_mode": "off"})
    p = app.InputPanel(lambda *_a: None, cfg)
    p.set_pending(PENDING)
    settle()
    p.cover(690, 110)
    heights = []
    for _ in range(3):
        p.open()
        settle()
        heights.append(p.height())
        p.hide()
        settle()
    check("the same height after opening three times", len(set(heights)) == 1, str(heights))
    p.deleteLater()
    settle()


def test_glow_geometry() -> None:
    print("Outline position")
    avail = QRectF(0, 0, 1920, 1152)
    pad = glass.GLOW_PAD
    geo, inside = glass.glow_geometry(QRectF(100, 80, 1200, 800), avail)
    check("normal window: the edge outside, larger by GLOW_PAD", not inside and
          geo == QRectF(100 - pad, 80 - pad, 1200 + 2 * pad, 800 + 2 * pad), str(geo))
    geo, inside = glass.glow_geometry(QRectF(0, 0, 1920, 1152), avail)
    check("maximised window (fills the work area): the edge inside, on screen",
          inside and geo == QRectF(0, 0, 1920, 1152), str(geo))
    geo, inside = glass.glow_geometry(QRectF(0, 0, 960, 1152), avail)
    check("window snapped to the left half: stays outside (does not fill the work area)", not inside)
    g = glass.EdgeGlow()
    g.place(0, 0, 1920, 1152, avail)
    check("EdgeGlow stays on screen when maximised",
          g.geometry().left() >= 0 and g.geometry().top() >= 0
          and g.geometry().right() <= 1919 and g.geometry().bottom() <= 1151, str(g.geometry()))
    g.place(100, 80, 1200, 800, avail)
    check("EdgeGlow around the visible frame for a normal window", g.geometry().left() == 100 - pad
          and g.geometry().width() == 1200 + 2 * pad, str(g.geometry()))


def test_frame_rect() -> None:
    print("Visible frame (DWM)")
    check("invalid window: None (GetWindowRect's fallback)", tracker.frame_rect(0) is None)
    fg = ctypes.windll.user32.GetForegroundWindow()
    if not fg:
        print("  [--] no foreground window, the real-window check is skipped")
        return
    w, f = tracker.window_rect(fg), tracker.frame_rect(fg)
    check("the visible frame is inside GetWindowRect", w is not None and f is not None
          and w[0] <= f[0] and w[1] <= f[1] and f[2] <= w[2] and f[3] <= w[3], f"{w} ⊇ {f}")


def main() -> int:
    test_first_show()
    test_reopen()
    test_glow_geometry()
    test_frame_rect()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
