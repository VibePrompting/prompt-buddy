"""A mentett promptok relevancia-szűrése (relevance.py) és a Mentett fül listája.

Futtatás:
    python tests/test_relevance.py

API-hívás nincs; a panelpróba képernyő nélkül (offscreen) fut, ideiglenes vaulttal és
beállításfájllal, így a valódi mentett promptokhoz nem nyúl.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
config.save({**config.load(), "ui_lang": "hu"})   # ezek a tesztek a magyar vault-elrendezést feltételezik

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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def ids(query: str) -> list[int] | None:
    r = relevance.rank(query, SAVED)
    return None if r is None else [i for i, _s in r]


def test_rank() -> None:
    print("Relevancia")
    cases = [
        ("PowerShell szkript kellene, ami a PDF fájlokat egy másik mappába teszi", [0]),
        ("powershell szkript ami a pdf fajlokat mozgatja", [0]),             # ékezet nélkül
        ("POWERSHELL SZKRIPTET IRJ A FÁJLOKHOZ", [0]),                        # nagybetű
        ("Összefoglaló kell a mai értekezletről a vezetőségnek", [1]),        # ragozott alakok
        ("A proforma számlák adatait tedd táblázatba", [2]),
        ("Írj egy LinkedIn posztot a termékbevezetésről", [3]),                 # vegyes nyelv
        ("Magyarázd el egy számpéldával, hogyan működik a DCF értékelés", [4]),
        # (ismert korlát: angol prompt és magyar mentett prompt egyetlen közös rövidítéssel,
        # pl. „DCF”, a küszöb alá esik; a valódi naplón az alacsonyabb küszöb zajt engedne át)
        ("The Python script fails with KeyError on the config file", [5]),
    ]
    for query, want in cases:
        got = ids(query)
        check(f"„{query[:50]}” → {want}", got is not None and got[:1] == want and
              all(i in want for i in got), f"kapott: {got}")
    long_doc = ("Javítsd a Prompt Buddy két hibáját. Hibás méret és pozíció az első megjelenéskor: "
                "a szövegdoboz néha nem illeszkedik a Claude beviteli dobozára, a panel mérete "
                "gépelés után helyes. Reprodukáld, nevezd meg a gyökérokát, írj tesztet. "
                + "Ne refaktorálj, minimális diff, a meglévő kódstílust kövesd. " * 6)
    r = relevance.rank("Javítsd a Prompt Buddy hibáját a panel méretével kapcsolatban",
                       SAVED + [long_doc])
    check("hosszú, ugyanarról szóló mentett prompt is megjelenik (nem bünteti a hosszt)",
          r is not None and [i for i, _s in r][:1] == [len(SAVED)], str(r))
    check("nincs kapcsolódó: üres lista", ids("Mi lesz holnap az időjárás Budapesten délután?") == [],
          str(ids("Mi lesz holnap az időjárás Budapesten délután?")))
    check("csak töltelékszavak: üres lista vagy nincs szűrés",
          ids("Kérlek, írj nekem valamit, hogy legyen") in ([], None))


def test_edges() -> None:
    print("Határesetek")
    check("üres prompt: nincs szűrés (None)", relevance.rank("", SAVED) is None)
    check("csak szóközök: nincs szűrés", relevance.rank("   \n ", SAVED) is None)
    check("egy szó: nincs szűrés", relevance.rank("PowerShell", SAVED) is None)
    check("üres mentett lista: üres eredmény", relevance.rank("PowerShell szkript PDF", []) == [])
    t3 = relevance.terms("MŰKÖDIK működik mukodik")
    check("ékezet és kis/nagybetű: ugyanaz a tő", len(t3) == 1 and sum(t3.values()) == 3, str(t3))
    check("magyar toldalék: egy tő", len(set(relevance.terms("táblázatot táblázatban táblázatba"))) == 1,
          str(relevance.terms("táblázatot táblázatban táblázatba")))
    check("ragozott alakok: fájlokat = fájlokhoz = fajlokat",
          len(set(relevance.terms("fájlokat fájlokhoz fajlokat"))) == 1)
    check("nem mos össze: értekezletről ≠ értékelést",
          len(set(relevance.terms("értekezletről értékelést"))) == 2,
          str(relevance.terms("értekezletről értékelést")))
    big = SAVED * 100                                      # 600 mentett prompt
    t = time.perf_counter()
    relevance.rank("PowerShell szkript a PDF fájlokhoz", big)
    ms = (time.perf_counter() - t) * 1000
    check("600 mentett promptnál is gyors (< 100 ms)", ms < 100, f"{ms:.1f} ms")


def test_panel() -> None:
    print("Mentett fül (offscreen panel)")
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
    check("üres prompt: minden mentett prompt látszik", sum(r[1] for r in rows()) == len(SAVED),
          f"{sum(r[1] for r in rows())} db")
    p._show_tab(0)
    p.edit.setPlainText("PowerShell szkript kellene a PDF fájlok áthelyezéséhez")
    p._show_tab(1)
    r = rows()
    check("aktuális prompt: csak a kapcsolódó látszik", [x[1] for x in r].count(True) == 1
          and "PowerShell" in r[0][0], str([x[0][:30] for x in r]))
    check("az elrejtettekről tájékoztató sor (nem kattintható)", not r[-1][1] and "5" in r[-1][0],
          r[-1][0])
    p.search.setText("linkedin")
    check("a kereső az összes között keres (a nem kapcsolódót is megtalálja)",
          [x[1] for x in rows()].count(True) == 1 and "LinkedIn" in rows()[0][0])
    p.search.setText("")
    p._show_tab(0)
    p.edit.setPlainText("Mi lesz holnap az időjárás Budapesten délután?")
    p._show_tab(1)
    r = rows()
    check("nincs kapcsolódó: csak a tájékoztató sor", len(r) == 1 and not r[0][1], r[0][0] if r else "")
    p.saved_list.itemClicked.emit(p.saved_list.item(0))    # a tájékoztató sorra kattintás: semmi
    # (a panel nincs megjelenítve, ezért a láthatóságot az isHidden() mutatja)
    check("a tájékoztató sorra kattintás nem tölt be semmit", not p.page_saved.isHidden())
    p._show_tab(0)
    p.edit.setPlainText("A proforma számlák adatait tedd táblázatba")
    p._show_tab(1)
    first = p.saved_list.item(0)
    p.saved_list.itemClicked.emit(first)
    check("kapcsolódó betöltése a segédbe a korábbiak szerint",
          not p.page_help.isHidden() and "proforma" in p.edit.toPlainText())
    files = sorted(x.name for x in (vault_dir / "50 Prompt Buddy" / "Mentett promptok").glob("*.md"))
    check("a mentett fájlok érintetlenek", len(files) == len(SAVED))
    p.close()
    qapp.processEvents()


def main() -> int:
    test_rank()
    test_edges()
    test_panel()
    print()
    if FAILS:
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
