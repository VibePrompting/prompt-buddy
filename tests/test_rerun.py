"""Ritkább újraelemzés (2026-11-12, költségcsökkentés 1. lépés).

A kérdések és a kék javaslatok (a drága hívások) eddig minden 1 mp-es gépelési szünet után
újra lefutottak, és a futó hívások eredményét a következő leütés eldobta: 2026-11-02 óta a
fizetett hívásoknak csak kb. harmada jelent meg. Most:
- a pontozás (Jev, szinte ingyenes) marad a rövid szünet után;
- a drága kör csak hosszabb szünet után, és csak érdemi változásnál fut (legalább néhány új
  vagy megváltozott szó, vagy új mondat); a javaslat vagy a szövegjóslás elfogadása nem az;
- amíg egy drága kör fut, nem indul új; a végén legfeljebb egy pótló kör jön;
- a kis gépelés közben megérkező eredmény nem vész el;
- mód- vagy szintváltás és a kézi frissítés (↻ gomb, F5) mindig újrafuttat.

Futtatás:
    python tests/test_rerun.py

API nélkül fut (hamis elemző függvényekkel), ideiglenes beállításokkal, offscreen.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_rerun_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import analyzer  # noqa: E402
import journal  # noqa: E402

journal.LOG_DIR = TMP / "naplo"
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


BASE = "Írj egy PowerShell szkriptet, ami a Letöltések mappából átmásolja a PDF fájlokat"


def test_substantive_change() -> None:
    print("Mikor érdemi a változás (substantive_change)")
    import app
    sc = app.substantive_change
    check("az első elemzés mindig fut", sc("", BASE))
    check("egy elírás javítása nem érdemi", not sc(BASE, BASE.replace("szkriptet", "szkriptett")))
    check("két új szó nem érdemi", not sc(BASE, BASE + " a Dokumentumokba"))
    check(f"{app.DEEP_MIN_WORDS} új szó érdemi",
          sc(BASE, BASE + " a Dokumentumok mappába, és írja ki a fájlok számát is"))
    check("egy új mondat érdemi", sc(BASE + ".", BASE + ". Naplózz."))
    check("csak szóköz vagy sortörés nem érdemi", not sc(BASE, BASE.replace(" ", "  ") + "\n"))
    check("egy írásjel a végén nem érdemi", not sc(BASE, BASE + "."))


class Fakes:
    """Hamis elemző függvények: számolnak, és kérésre megvárják a `gate` eseményt."""

    def __init__(self) -> None:
        self.calls = {"score": 0, "questions": 0, "autofix": 0}
        self.texts: list[str] = []
        self.gate = threading.Event()
        self.gate.set()

    def score(self, text, cfg, *a, **k):
        self.calls["score"] += 1
        return {"score": 50, "scores": {d: 50 for d in analyzer.DIMS}, "provider": "haiku", "latency_ms": 1}

    def questions(self, text, *a, **k):
        self.gate.wait(5)
        self.calls["questions"] += 1
        self.texts.append(text)
        return {"questions": [], "filled": [], "covered": []}

    def autofix(self, text, level, cfg, *a, **k):
        self.gate.wait(5)
        self.calls["autofix"] += 1
        return [{"op": "replace", "find": "PowerShell", "replace": "PowerShell 5.1",
                 "category": "konkretsag", "reason": "verzió"}]


def wait(qapp, pred, timeout: float = 3.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def test_panel() -> None:
    print("A panel viselkedése (hamis elemzővel, offscreen)")
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent, QTextCursor
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    f = Fakes()
    orig = analyzer.score, analyzer.questions, analyzer.autofix
    analyzer.score, analyzer.questions, analyzer.autofix = f.score, f.questions, f.autofix
    try:
        (TMP / "vault").mkdir(exist_ok=True)
        cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), mode="api", fix_level=2,
                   complete_mode="off", vault_log=False, panel_theme="classic")
        p = app.InputPanel(lambda *_a: None, cfg)
        p.show()
        deep = lambda: f.calls["autofix"]          # noqa: E731

        def idle() -> bool:          # a drága kör minden hívása lezárult (a jelzés is feldolgozva)
            return wait(qapp, lambda: p._deep_busy == 0)

        def type_and_pause(text: str) -> None:
            """Mintha begépelné és megállna: a valódi időzítők helyett kézzel lép."""
            p.edit.setPlainText(text)
            p.timer.stop()
            p.deep_timer.stop()
            p._maybe_deep()

        p.edit.setPlainText(BASE)
        check("gépelés után a pontozás a rövid szünettel indul",
              p.timer.isActive() and p.timer.interval() == cfg["pause_ms"])
        check(f"a drága kör a hosszabb szünettel ({app.DEEP_PAUSE_MS} ms)",
              p.deep_timer.isActive() and p.deep_timer.interval() == app.DEEP_PAUSE_MS)
        p.deep_timer.stop()
        p.timer.stop()
        p._start_analysis()
        check("a rövid szünet csak pontoz",
              wait(qapp, lambda: f.calls["score"] == 1) and f.calls["questions"] == 0 and deep() == 0)
        p._maybe_deep()
        check("a hosszabb szünet után kérdések és javítás",
              wait(qapp, lambda: deep() == 1 and f.calls["questions"] == 1) and idle())
        check("a javaslat megjelenik", wait(qapp, lambda: len(p._edits) == 1))

        type_and_pause(BASE.replace("szkriptet", "szkriptett"))
        idle()
        check("egy elírás után nincs új drága kör", deep() == 1, str(f.calls))

        type_and_pause(BASE + " a Dokumentumok mappába, és írja ki a fájlok számát is")
        check("érdemi változás után új kör", wait(qapp, lambda: deep() == 2) and idle())

        # amíg fut, nem indul új; a végén egy pótló kör
        f.gate.clear()
        type_and_pause(BASE + ". Naplózz minden lépést egy log fájlba a Temp mappában.")
        type_and_pause(BASE + ". Naplózz minden lépést egy log fájlba a Temp mappában. Utána tömörítsd.")
        check("futó kör közben nem indul új", p._deep_busy == 2 and deep() == 2, f"busy={p._deep_busy}")
        p.edit.moveCursor(QTextCursor.End)
        p.edit.insertPlainText("x")                     # kis gépelés a hívás alatt
        p.timer.stop()
        p.deep_timer.stop()
        f.gate.set()
        check("a végén egyetlen pótló kör", wait(qapp, lambda: deep() == 4) and
              f.texts[-1].endswith("Utána tömörítsd.x"), str(f.calls))
        idle()
        check("nem indul több", deep() == 4, str(f.calls))
        check("a kis gépelés közben érkezett eredmény nem veszett el", len(p._edits) == 1)

        # az elfogadott javaslat nem indít új kört
        p._accept_edit(p._edits[0])
        p.timer.stop()
        p.deep_timer.stop()
        p._maybe_deep()
        idle()
        check("a javaslat elfogadása nem indít drága kört", deep() == 4, str(f.calls))

        # módváltás és kézi frissítés
        p._rerun_soon()
        check("mód- vagy szintváltás mindig újrafuttat", wait(qapp, lambda: deep() == 5) and idle())
        p.rerun_btn.click()
        check("a ↻ gomb újrafuttat", wait(qapp, lambda: deep() == 6) and idle())
        p.eventFilter(p.edit, QKeyEvent(QEvent.KeyPress, Qt.Key_F5, Qt.NoModifier))
        check("az F5 is", wait(qapp, lambda: deep() == 7))

        p.edit.clear()
        check("kitörölt szövegnél nincs drága kör", not p.deep_timer.isActive())
        p.close()
        qapp.processEvents()
    finally:
        analyzer.score, analyzer.questions, analyzer.autofix = orig


def test_review_fixes() -> None:
    print("A kódellenőrzés észrevételei (offscreen)")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    sc = app.substantive_change
    check("tizedes pont (v3.5) nem új mondat", not sc(BASE, BASE + " v3.5"))
    check("pont nélküli prompt után hozzáírt mondat: a mondatszám nem dönt egyedül",
          not sc(BASE, BASE + " a log"))
    f = Fakes()
    orig = analyzer.score, analyzer.questions, analyzer.autofix, analyzer.rewrite_and_score
    analyzer.score, analyzer.questions, analyzer.autofix = f.score, f.questions, f.autofix
    analyzer.rewrite_and_score = lambda *a, **k: {"text": BASE + " (átírva)", "after": None, "truncated": False}
    try:
        (TMP / "vault").mkdir(exist_ok=True)
        base = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), mode="api", fix_level=2,
                    complete_mode="off", vault_log=False)

        def idle(p) -> bool:
            return wait(qapp, lambda: p._deep_busy == 0)

        # 1. irányított kártya: a pontszám nem marad "foglalt" a drága kör után
        p = app.InputPanel(lambda *_a: None, dict(base, panel_theme="clean_card"))
        p.show()
        p.edit.setPlainText(BASE)
        p.timer.stop(); p.deep_timer.stop()
        p._start_analysis()
        wait(qapp, lambda: p._scores is not None)     # a pontszám már megjött, mielőtt a kör indul
        p._maybe_deep()
        check("irányított mód: a kör után a pontszám nem marad halványítva",
              idle(p) and wait(qapp, lambda: p.score_chip.number.property("busy") is False),
              str(p.score_chip.number.property("busy")))
        # 2. a válaszidő a drága kör saját kezdetétől
        p._t0 = time.time() - 30                      # mintha a pontozás régen indult volna
        p.edit.setPlainText(BASE + ". Naplózz minden lépést egy log fájlba.")
        p.timer.stop(); p.deep_timer.stop()
        p._maybe_deep()
        idle(p)
        lat = (p._session or {}).get("fix_runs", [{}])[-1].get("latency_ms", 10 ** 9)
        check("a javítás válaszideje a kör kezdetétől számít (nem a pontozásétól)", lat < 5000, str(lat))
        # 3. átírás és küldés: nem indul utána fizetett kör
        p.edit.setPlainText(BASE + " és a Képek mappából a PNG fájlokat is, almappákkal együtt, dátum szerint")
        check("gépelés után a drága kör időzítve", p.deep_timer.isActive())
        p._start_rewrite()
        check("átírás indításakor a drága kör időzítője leáll", not p.deep_timer.isActive())
        idle(p)
        p.edit.setPlainText(BASE + " és a Zene mappából az MP3 fájlokat is, almappákkal együtt, név szerint")
        p._submit(send=False)
        check("küldéskor (átadáskor) is leáll", not p.deep_timer.isActive())
        # 5. a kérdésre adott válasz mondata kérésre újraelemez
        p.edit.setPlainText(BASE)
        p.timer.stop(); p.deep_timer.stop()
        p._maybe_deep(force=True)
        idle(p)
        n = f.calls["questions"]
        p._append_sentence("The output should be a log file.")
        p.deep_timer.timeout.emit()
        check("a válaszként hozzáírt mondat után új kör (rövid mondatnál is)",
              wait(qapp, lambda: f.calls["questions"] == n + 1) and idle(p), str(f.calls))
        # 7–8. gyors mód- és szintváltás: egyetlen kör; az újrakezdés törli a kényszerítést
        n = f.calls["questions"]
        p._rerun_soon(); p._rerun_soon()
        check("két gyors módváltás egy időzítőn osztozik", p.deep_timer.isActive())
        p.deep_timer.timeout.emit()
        idle(p)
        time.sleep(0.3); qapp.processEvents()
        check("…és egyetlen kört indít", f.calls["questions"] == n + 1, str(f.calls))
        p._deep_requested = True
        p._reset_suggestions()
        check("az újrakezdés törli a kért és a függő kényszerítést",
              not p._deep_requested and not p._deep_force and not p._deep_pending)
        p.close()
        # 4. offline módban nincs költség: minden szünet után frissül
        f2 = Fakes()
        analyzer.questions = f2.questions
        p = app.InputPanel(lambda *_a: None, dict(base, mode="offline", panel_theme="classic"))
        p.show()
        p.edit.setPlainText(BASE)
        p.timer.stop(); p.deep_timer.stop()
        p._maybe_deep(); idle(p)
        p.edit.setPlainText(BASE + " a")
        p.timer.stop(); p.deep_timer.stop()
        p._maybe_deep()
        check("offline módban egy szó is új kört indít (nincs mit spórolni)",
              wait(qapp, lambda: f2.calls["questions"] == 2) and idle(p), str(f2.calls))
        check("a pontozás előtt lefutó kör is naplózódik (nincs elszálló hiba)",
              bool(p._session and len(p._session["analyses"]) == 2),
              str(len((p._session or {}).get("analyses", []))))
        p.close()
        qapp.processEvents()
    finally:
        analyzer.score, analyzer.questions, analyzer.autofix, analyzer.rewrite_and_score = orig


def main() -> int:
    test_substantive_change()
    test_panel()
    test_review_fixes()
    print()
    if FAILS:
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
