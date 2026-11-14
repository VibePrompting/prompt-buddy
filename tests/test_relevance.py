"""Relevance filtering of saved prompts (relevance.py) and the Saved tab's list.

Run:
    python tests/test_relevance.py

No API calls; the panel test runs without a screen (offscreen), with a temporary vault and
settings file, so the real saved prompts are not touched.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_rel_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
config.save({**config.load(), "ui_lang": "hu"})   # these tests assume the Hungarian vault layout

import relevance  # noqa: E402

FAILS: list[str] = []

SAVED = [
    "Írj egy PowerShell szkriptet, ami a Letöltések mappából áthelyezi a PDF fájlokat a Dokumentumokba.",
    "Foglald össze a heti értekezlet jegyzetét 5 pontban a vezetőségnek, tömören.",
    "Készíts táblázatot a beszállítók proforma számláiról: szállító, összeg, pénznem, fizetési határidő.",
    "Write a LinkedIn post about our new product launch for marketing managers.",
    "Magyarázd el a DCF értékelést egy egyetemi beadandóhoz, számpéldával és képletekkel.",
    "Debug this Python function: it raises KeyError when the JSON config file is missing a field.",
]


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def ids(query: str) -> list[int] | None:
    r = relevance.rank(query, SAVED)
    return None if r is None else [i for i, _s in r]


def test_rank() -> None:
    print("Relevance")
    cases = [
        ("PowerShell szkript kellene, ami a PDF fájlokat egy másik mappába teszi", [0]),
        ("powershell szkript ami a pdf fajlokat mozgatja", [0]),             # without accents
        ("POWERSHELL SZKRIPTET IRJ A FÁJLOKHOZ", [0]),                        # upper case
        ("Összefoglaló kell a mai értekezletről a vezetőségnek", [1]),        # inflected forms
        ("A proforma számlák adatait tedd táblázatba", [2]),
        ("Írj egy LinkedIn posztot a termékbevezetésről", [3]),                 # mixed language
        ("Magyarázd el egy számpéldával, hogyan működik a DCF értékelés", [4]),
        # (known limit: an English prompt and a Hungarian saved prompt sharing a single abbreviation,
        # e.g. "DCF", fall below the threshold; on the real log a lower threshold would let noise through)
        ("The Python script fails with KeyError on the config file", [5]),
    ]
    for query, want in cases:
        got = ids(query)
        check(f"„{query[:50]}” → {want}", got is not None and got[:1] == want and
              all(i in want for i in got), f"got: {got}")
    long_doc = ("Javítsd a Prompt Buddy két hibáját. Hibás méret és pozíció az első megjelenéskor: "
                "a szövegdoboz néha nem illeszkedik a Claude beviteli dobozára, a panel mérete "
                "gépelés után helyes. Reprodukáld, nevezd meg a gyökérokát, írj tesztet. "
                + "Ne refaktorálj, minimális diff, a meglévő kódstílust kövesd. " * 6)
    r = relevance.rank("Javítsd a Prompt Buddy hibáját a panel méretével kapcsolatban",
                       SAVED + [long_doc])
    check("a long saved prompt about the same thing shows up too (length is not penalised)",
          r is not None and [i for i, _s in r][:1] == [len(SAVED)], str(r))
    check("nothing related: empty list", ids("Mi lesz holnap az időjárás Budapesten délután?") == [],
          str(ids("Mi lesz holnap az időjárás Budapesten délután?")))
    check("only filler words: empty list or no filtering",
          ids("Kérlek, írj nekem valamit, hogy legyen") in ([], None))


def test_edges() -> None:
    print("Edge cases")
    check("empty prompt: no filtering (None)", relevance.rank("", SAVED) is None)
    check("only spaces: no filtering", relevance.rank("   \n ", SAVED) is None)
    check("one word: no filtering", relevance.rank("PowerShell", SAVED) is None)
    check("empty saved list: empty result", relevance.rank("PowerShell szkript PDF", []) == [])
    t3 = relevance.terms("MŰKÖDIK működik mukodik")
    check("accents and case: the same stem", len(t3) == 1 and sum(t3.values()) == 3, str(t3))
    check("Hungarian suffix: one stem", len(set(relevance.terms("táblázatot táblázatban táblázatba"))) == 1,
          str(relevance.terms("táblázatot táblázatban táblázatba")))
    check("inflected forms: fájlokat = fájlokhoz = fajlokat",
          len(set(relevance.terms("fájlokat fájlokhoz fajlokat"))) == 1)
    check("no false merge: értekezletről ≠ értékelést",
          len(set(relevance.terms("értekezletről értékelést"))) == 2,
          str(relevance.terms("értekezletről értékelést")))
    big = SAVED * 100                                      # 600 saved prompts
    t = time.perf_counter()
    relevance.rank("PowerShell szkript a PDF fájlokhoz", big)
    ms = (time.perf_counter() - t) * 1000
    check("fast with 600 saved prompts too (< 100 ms)", ms < 100, f"{ms:.1f} ms")


def test_panel() -> None:
    print("Saved tab (offscreen panel)")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    import app
    import i18n
    import saved
    qapp = QApplication.instance() or QApplication([])
    vault_dir = TMP / "vault"
    vault_dir.mkdir()
    for text in SAVED:
        saved.save(str(vault_dir), text, None)
    cfg = config.load()
    cfg.update({"vault_path": str(vault_dir), "mode": "offline", "complete_mode": "off"})
    i18n.set_language("hu")
    p = app.InputPanel(lambda *_a: None, cfg)

    def rows() -> list[tuple[str, bool]]:
        return [(p.saved_list.item(i).text(), bool(p.saved_list.item(i).data(Qt.UserRole)))
                for i in range(p.saved_list.count())]

    p._show_tab(1)
    check("empty prompt: every saved prompt is shown", sum(r[1] for r in rows()) == len(SAVED),
          f"{sum(r[1] for r in rows())} items")
    p._show_tab(0)
    p.edit.setPlainText("PowerShell szkript kellene a PDF fájlok áthelyezéséhez")
    p._show_tab(1)
    r = rows()
    check("current prompt: only the related one is shown", [x[1] for x in r].count(True) == 1
          and "PowerShell" in r[0][0], str([x[0][:30] for x in r]))
    check("an information line about the hidden ones (not clickable)", not r[-1][1] and "5" in r[-1][0],
          r[-1][0])
    p.search.setText("linkedin")
    check("the search searches all of them (finds the unrelated one too)",
          [x[1] for x in rows()].count(True) == 1 and "LinkedIn" in rows()[0][0])
    p.search.setText("")
    p._show_tab(0)
    p.edit.setPlainText("Mi lesz holnap az időjárás Budapesten délután?")
    p._show_tab(1)
    r = rows()
    check("nothing related: only the information line", len(r) == 1 and not r[0][1], r[0][0] if r else "")
    p.saved_list.itemClicked.emit(p.saved_list.item(0))    # clicking the information line: nothing
    # (the panel is not shown, so visibility is shown by isHidden())
    check("clicking the information line loads nothing", not p.page_saved.isHidden())
    p._show_tab(0)
    p.edit.setPlainText("A proforma számlák adatait tedd táblázatba")
    p._show_tab(1)
    first = p.saved_list.item(0)
    p.saved_list.itemClicked.emit(first)
    check("loading a related one into the assistant as before",
          not p.page_help.isHidden() and "proforma" in p.edit.toPlainText())
    files = sorted(x.name for x in (vault_dir / "50 Prompt Buddy" / "Mentett promptok").glob("*.md"))
    check("the saved files are untouched", len(files) == len(SAVED))
    p.close()
    qapp.processEvents()


def main() -> int:
    test_rank()
    test_edges()
    test_panel()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
