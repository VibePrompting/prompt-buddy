"""Az overlay geometriája: a panel mérete az első megjelenéskor, és a körvonal helye.

Futtatás:
    python tests/test_overlay_geometry.py

API-hívás nincs; a panel képernyő nélkül (offscreen) épül fel, ideiglenes beállításfájllal.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.

1. hiba (2026-10-16): a panel az első megjelenéskor túl magas volt (pl. 359 px a helyes 229 px
   helyett), és csak az első leütés után lett jó. Gyökérok: a cover() a megjelenés előtt mért,
   a soha nem látott gyerekelemek elavult méret-gyorsítótárával, utána pedig csak
   tartalomváltozás mért újra.
2. hiba (2026-10-16): a körvonal a GetWindowRect-et használta, ami a láthatatlan átméretező
   szegélyt is tartalmazza; maximalizált ablaknál a fény teljesen a képernyőn kívülre esett.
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
config.CFG_DIR = TMP / "cfg"                     # a valódi config.json érintetlen marad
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def settle() -> None:
    for _ in range(5):
        QAPP.processEvents()


def test_first_show() -> None:
    print("Panel mérete az első megjelenéskor (gépelés nélkül)")
    for lang_code in ("hu", "en"):
        i18n.set_language(lang_code)
        for pending in (False, True):
            for box_w, box_h in ((690, 110), (690, 60), (520, 140)):
                cfg = config.load()
                cfg.update({"mode": "offline", "complete_mode": "off"})
                p = app.InputPanel(lambda *_a: None, cfg)
                bottom = 900                           # a Claude doboz alsó éle (logikai px)

                def place(p=p):                        # mint a Controller.apply
                    p.cover(box_w, box_h)
                    p.move(100 - app.PANEL_PAD, bottom + app.PANEL_PAD - p.height())
                p.resized.connect(place)
                if pending:
                    p.set_pending(PENDING)
                settle()                               # a Controller is enged az eseményhurkon
                place()
                p.open()
                settle()
                first, first_bottom = p.height(), p.geometry().bottom()
                p.edit.insertPlainText("a")            # a régi kerülőút: egy betű
                settle()
                typed = p.height()
                label = (f"{lang_code}, {'visszajelzés-sorral' if pending else 'anélkül'}, "
                         f"doboz {box_w}×{box_h}")
                check(f"{label}: első megjelenés = egy betű utáni magasság",
                      first == typed, f"{first} px vs {typed} px")
                check(f"{label}: az alsó él a doboz alján",
                      first_bottom == bottom + app.PANEL_PAD - 1, f"alsó él {first_bottom}")
                p.hide()
                p.deleteLater()
                settle()
    i18n.set_language("hu")


def test_reopen() -> None:
    print("Újranyitás (több egymás utáni megjelenés)")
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
    check("háromszori megnyitás után is ugyanaz a magasság", len(set(heights)) == 1, str(heights))
    p.deleteLater()
    settle()


def test_glow_geometry() -> None:
    print("Körvonal helye")
    avail = QRectF(0, 0, 1920, 1152)
    pad = glass.GLOW_PAD
    geo, inside = glass.glow_geometry(QRectF(100, 80, 1200, 800), avail)
    check("normál ablak: a perem kívül, GLOW_PAD-dal nagyobb", not inside and
          geo == QRectF(100 - pad, 80 - pad, 1200 + 2 * pad, 800 + 2 * pad), str(geo))
    geo, inside = glass.glow_geometry(QRectF(0, 0, 1920, 1152), avail)
    check("maximalizált ablak (kitölti a munkaterületet): a perem belül, a képernyőn",
          inside and geo == QRectF(0, 0, 1920, 1152), str(geo))
    geo, inside = glass.glow_geometry(QRectF(0, 0, 960, 1152), avail)
    check("bal felére igazított ablak: kívül marad (nem tölti ki a munkaterületet)", not inside)
    g = glass.EdgeGlow()
    g.place(0, 0, 1920, 1152, avail)
    check("EdgeGlow maximalizálva a képernyőn belül marad",
          g.geometry().left() >= 0 and g.geometry().top() >= 0
          and g.geometry().right() <= 1919 and g.geometry().bottom() <= 1151, str(g.geometry()))
    g.place(100, 80, 1200, 800, avail)
    check("EdgeGlow normál ablaknál a látható keret köré", g.geometry().left() == 100 - pad
          and g.geometry().width() == 1200 + 2 * pad, str(g.geometry()))


def test_frame_rect() -> None:
    print("Látható keret (DWM)")
    check("érvénytelen ablak: None (a GetWindowRect tartaléka)", tracker.frame_rect(0) is None)
    fg = ctypes.windll.user32.GetForegroundWindow()
    if not fg:
        print("  [--] nincs előtérablak, a valódi ablakos ellenőrzés kimarad")
        return
    w, f = tracker.window_rect(fg), tracker.frame_rect(fg)
    check("a látható keret a GetWindowRect-en belül van", w is not None and f is not None
          and w[0] <= f[0] and w[1] <= f[1] and f[2] <= w[2] and f[3] <= w[3], f"{w} ⊇ {f}")


def main() -> int:
    test_first_show()
    test_reopen()
    test_glow_geometry()
    test_frame_rect()
    print()
    if FAILS:
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
