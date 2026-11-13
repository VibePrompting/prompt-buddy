"""A szövegjóslás nem ajánlhatja fel azt, ami már le van írva (a felhasználó 2026-11-04-i képei).

Futtatás:
    python tests/test_ghost_echo.py

API-hívás nincs: a modell válaszát a teszt adja, a valódi hibás válaszok mintájára.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + ("" if ok else f"  (kapott: {got!r}, várt: {want!r})"))
    if not ok:
        FAILS.append(name)


def main() -> None:
    print("A képeken látott ismétlések")
    check("hosszú, szó szerinti ismétlés szóköz után",
          ghost("kiprobáltam az ujitásokat:\nnem tetszik hogy Ctrl+→ kell nyomnom hogy csak a következő "
                "szót fogadja el ",
                "nem tetszik hogy Ctrl+→ kell nyomnom hogy csak a következő szót fogadja el, "
                "szeretném ha egy gombbal"),
          ", szeretném ha egy gombbal")
    check("javított alakban ismétel",
          ghost("majd ha megvan ellenőrzöd, hogy mindent helyesen konfiguráltunk e majd ",
                "ellenőrzöd, hogy mindent helyesen konfiguráltunk-e, majd tesztelsz egy egyszerű "
                "klón paranccsal"),
          "tesztelsz egy egyszerű klón paranccsal")
    check("átfogalmazza a végét: inkább semmi",
          ghost("itt vannak az általad kért képek a claude és chatgpt model és effort választás ",
                "kért képek a claude és chatgpt modell és erőfeszítés szint kiválasztásáról"),
          "")
    print("Ami eddig is jó volt, marad")
    check("valódi folytatás szóköz után",
          ghost("Írj egy rövid összefoglalót a csapatnak ", "a múlt heti kiadásról"),
          "a múlt heti kiadásról")
    check("félszó folytatása", ghost("Készíts egy Dokum", "Dokumentumok listáját"), "entumok listáját")
    check("kész szó után új szó", ghost("explain why it", "it doesn't work here"), " doesn't work here")
    check("egy-két közös szó nem ismétlés",
          ghost("A parser hibát dob a fájl olvasásakor, ", "a hibát naplózd egy külön fájlba"),
          "a hibát naplózd egy külön fájlba")
    print(f"\n{'Minden ellenőrzés sikeres.' if not FAILS else f'{len(FAILS)} hiba: {FAILS}'}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
