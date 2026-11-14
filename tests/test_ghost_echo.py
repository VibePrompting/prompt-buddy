"""Predictive text must not offer what is already written (the user's screenshots of 2026-11-04).

Run:
    python tests/test_ghost_echo.py

No API calls: the test supplies the model's answer, modelled on the real faulty answers.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import analyzer  # noqa: E402
import completer  # noqa: E402

FAILS: list[str] = []
CFG = {"analyze_model": "x", "complete_model": "x"}


def ghost(text: str, answer: str, stop: str = "end_turn") -> str:
    orig = analyzer._ask_full
    analyzer._ask_full = lambda *_a, **_k: (answer, stop)
    try:
        return completer.llm_complete(text, CFG)
    finally:
        analyzer._ask_full = orig


def check(name: str, got: str, want: str) -> None:
    ok = got == want
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + ("" if ok else f"  (got: {got!r}, expected: {want!r})"))
    if not ok:
        FAILS.append(name)


def main() -> None:
    print("Repetitions seen in the screenshots")
    check("long verbatim repetition after a space",
          ghost("kiprobáltam az ujitásokat:\nnem tetszik hogy Ctrl+→ kell nyomnom hogy csak a következő "
                "szót fogadja el ",
                "nem tetszik hogy Ctrl+→ kell nyomnom hogy csak a következő szót fogadja el, "
                "szeretném ha egy gombbal"),
          ", szeretném ha egy gombbal")
    check("repeats in a corrected form",
          ghost("majd ha megvan ellenőrzöd, hogy mindent helyesen konfiguráltunk e majd ",
                "ellenőrzöd, hogy mindent helyesen konfiguráltunk-e, majd tesztelsz egy egyszerű "
                "klón paranccsal"),
          "tesztelsz egy egyszerű klón paranccsal")
    check("rewords the end: better nothing",
          ghost("itt vannak az általad kért képek a claude és chatgpt model és effort választás ",
                "kért képek a claude és chatgpt modell és erőfeszítés szint kiválasztásáról"),
          "")
    print("What was right before stays right")
    check("real continuation after a space",
          ghost("Írj egy rövid összefoglalót a csapatnak ", "a múlt heti kiadásról"),
          "a múlt heti kiadásról")
    check("continuing a half word", ghost("Készíts egy Dokum", "Dokumentumok listáját"), "entumok listáját")
    check("a new word after a finished word", ghost("explain why it", "it doesn't work here"), " doesn't work here")
    check("one or two shared words are not a repetition",
          ghost("A parser hibát dob a fájl olvasásakor, ", "a hibát naplózd egy külön fájlba"),
          "a hibát naplózd egy külön fájlba")
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
