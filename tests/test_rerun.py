"""Less frequent re-analysis (2026-11-12, cost reduction step 1).

The questions and the blue suggestions (the expensive calls) used to run again after every 1 s
typing pause, and the next keystroke threw away the result of the running calls: since
2026-11-02 only about a third of the paid calls ever showed up. Now:
- scoring (Jev, almost free) stays after the short pause;
- the expensive round runs only after a longer pause, and only on a substantive change (at least
  a few new or changed words, or a new sentence); accepting a suggestion or a prediction is not one;
- while an expensive round runs no new one starts; at most one catch-up round follows at the end;
- a result arriving during a little typing is not lost;
- a mode or level change and the manual refresh (↻ button, F5) always re-run.

Run:
    python tests/test_rerun.py

Runs without API (fake analyser functions), with temporary settings, offscreen.
Exit code: 0 = all checks passed, 1 = at least one failed.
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
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


BASE = "Írj egy PowerShell szkriptet, ami a Letöltések mappából átmásolja a PDF fájlokat"


def test_substantive_change() -> None:
    print("When a change is substantive (substantive_change)")
    import app
    sc = app.substantive_change
    check("the first analysis always runs", sc("", BASE))
    check("a typo fix is not substantive", not sc(BASE, BASE.replace("szkriptet", "szkriptett")))
    check("two new words are not substantive", not sc(BASE, BASE + " a Dokumentumokba"))
    check(f"{app.DEEP_MIN_WORDS} new words are substantive",
          sc(BASE, BASE + " a Dokumentumok mappába, és írja ki a fájlok számát is"))
    check("a new sentence is substantive", sc(BASE + ".", BASE + ". Naplózz."))
    check("only whitespace or a line break is not substantive", not sc(BASE, BASE.replace(" ", "  ") + "\n"))
    check("a punctuation mark at the end is not substantive", not sc(BASE, BASE + "."))


class Fakes:
    """Fake analyser functions: they count calls and, on request, wait for the `gate` event."""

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
    print("Panel behaviour (fake analyser, offscreen)")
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

        def idle() -> bool:          # every call of the expensive round has finished (the signal is processed too)
            return wait(qapp, lambda: p._deep_busy == 0)

        def type_and_pause(text: str) -> None:
            """As if typed in and paused: steps by hand instead of the real timers."""
            p.edit.setPlainText(text)
            p.timer.stop()
            p.deep_timer.stop()
            p._maybe_deep()

        p.edit.setPlainText(BASE)
        check("after typing, scoring starts with the short pause",
              p.timer.isActive() and p.timer.interval() == cfg["pause_ms"])
        check(f"the expensive round with the longer pause ({app.DEEP_PAUSE_MS} ms)",
              p.deep_timer.isActive() and p.deep_timer.interval() == app.DEEP_PAUSE_MS)
        p.deep_timer.stop()
        p.timer.stop()
        p._start_analysis()
        check("the short pause only scores",
              wait(qapp, lambda: f.calls["score"] == 1) and f.calls["questions"] == 0 and deep() == 0)
        p._maybe_deep()
        check("after the longer pause questions and fixes",
              wait(qapp, lambda: deep() == 1 and f.calls["questions"] == 1) and idle())
        check("the suggestion shows up", wait(qapp, lambda: len(p._edits) == 1))

        type_and_pause(BASE.replace("szkriptet", "szkriptett"))
        idle()
        check("no new expensive round after a typo fix", deep() == 1, str(f.calls))

        type_and_pause(BASE + " a Dokumentumok mappába, és írja ki a fájlok számát is")
        check("a new round after a substantive change", wait(qapp, lambda: deep() == 2) and idle())

        # while one runs no new one starts; one catch-up round at the end
        f.gate.clear()
        type_and_pause(BASE + ". Naplózz minden lépést egy log fájlba a Temp mappában.")
        type_and_pause(BASE + ". Naplózz minden lépést egy log fájlba a Temp mappában. Utána tömörítsd.")
        check("no new one starts while a round runs", p._deep_busy == 2 and deep() == 2, f"busy={p._deep_busy}")
        p.edit.moveCursor(QTextCursor.End)
        p.edit.insertPlainText("x")                     # a little typing during the call
        p.timer.stop()
        p.deep_timer.stop()
        f.gate.set()
        check("a single catch-up round at the end", wait(qapp, lambda: deep() == 4) and
              f.texts[-1].endswith("Utána tömörítsd.x"), str(f.calls))
        idle()
        check("no more start", deep() == 4, str(f.calls))
        check("the result that arrived during a little typing was not lost", len(p._edits) == 1)

        # an accepted suggestion does not start a new round
        p._accept_edit(p._edits[0])
        p.timer.stop()
        p.deep_timer.stop()
        p._maybe_deep()
        idle()
        check("accepting a suggestion does not start an expensive round", deep() == 4, str(f.calls))

        # mode change and manual refresh
        p._rerun_soon()
        check("a mode or level change always re-runs", wait(qapp, lambda: deep() == 5) and idle())
        p.rerun_btn.click()
        check("the ↻ button re-runs", wait(qapp, lambda: deep() == 6) and idle())
        p.eventFilter(p.edit, QKeyEvent(QEvent.KeyPress, Qt.Key_F5, Qt.NoModifier))
        check("F5 too", wait(qapp, lambda: deep() == 7))

        p.edit.clear()
        check("no expensive round for deleted text", not p.deep_timer.isActive())
        p.close()
        qapp.processEvents()
    finally:
        analyzer.score, analyzer.questions, analyzer.autofix = orig


def test_review_fixes() -> None:
    print("Code review findings (offscreen)")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    sc = app.substantive_change
    check("a decimal point (v3.5) is not a new sentence", not sc(BASE, BASE + " v3.5"))
    check("a sentence added after a prompt without a full stop: the sentence count does not decide alone",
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

        # 1. guided card: the score does not stay "busy" after the expensive round
        p = app.InputPanel(lambda *_a: None, dict(base, panel_theme="clean_card"))
        p.show()
        p.edit.setPlainText(BASE)
        p.timer.stop(); p.deep_timer.stop()
        p._start_analysis()
        wait(qapp, lambda: p._scores is not None)     # the score has arrived before the round starts
        p._maybe_deep()
        check("guided mode: after the round the score does not stay dimmed",
              idle(p) and wait(qapp, lambda: p.score_chip.number.property("busy") is False),
              str(p.score_chip.number.property("busy")))
        # 2. the latency counts from the expensive round's own start
        p._t0 = time.time() - 30                      # as if scoring had started long ago
        p.edit.setPlainText(BASE + ". Naplózz minden lépést egy log fájlba.")
        p.timer.stop(); p.deep_timer.stop()
        p._maybe_deep()
        idle(p)
        lat = (p._session or {}).get("fix_runs", [{}])[-1].get("latency_ms", 10 ** 9)
        check("the fix latency counts from the round's start (not from scoring's)", lat < 5000, str(lat))
        # 3. rewrite and send: no paid round starts afterwards
        p.edit.setPlainText(BASE + " és a Képek mappából a PNG fájlokat is, almappákkal együtt, dátum szerint")
        check("after typing the expensive round is scheduled", p.deep_timer.isActive())
        p._start_rewrite()
        check("starting a rewrite stops the expensive round's timer", not p.deep_timer.isActive())
        idle(p)
        p.edit.setPlainText(BASE + " és a Zene mappából az MP3 fájlokat is, almappákkal együtt, név szerint")
        p._submit(send=False)
        check("sending (handing over) stops it too", not p.deep_timer.isActive())
        # 5. the sentence from an answered question re-analyses on request
        p.edit.setPlainText(BASE)
        p.timer.stop(); p.deep_timer.stop()
        p._maybe_deep(force=True)
        idle(p)
        n = f.calls["questions"]
        p._append_sentence("The output should be a log file.")
        p.deep_timer.timeout.emit()
        check("a new round after the sentence added as an answer (even a short one)",
              wait(qapp, lambda: f.calls["questions"] == n + 1) and idle(p), str(f.calls))
        # 7–8. quick mode and level changes: a single round; restarting clears the forcing
        n = f.calls["questions"]
        p._rerun_soon(); p._rerun_soon()
        check("two quick mode changes share one timer", p.deep_timer.isActive())
        p.deep_timer.timeout.emit()
        idle(p)
        time.sleep(0.3); qapp.processEvents()
        check("…and start a single round", f.calls["questions"] == n + 1, str(f.calls))
        p._deep_requested = True
        p._reset_suggestions()
        check("restarting clears the requested and the pending forcing",
              not p._deep_requested and not p._deep_force and not p._deep_pending)
        p.close()
        # 4. offline mode has no cost: refreshed after every pause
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
        check("in offline mode even one word starts a new round (nothing to save)",
              wait(qapp, lambda: f2.calls["questions"] == 2) and idle(p), str(f2.calls))
        check("a round finishing before scoring is logged too (no stray error)",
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
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
