"""Earlier prompts on the Saved tab (history.py): without manual saving, from the local log.

Run:
    python tests/test_history.py

Runs with a temporary log, vault and settings file (the real ones are not touched), without API.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_hist_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import history  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import saved  # noqa: E402

FAILS: list[str] = []
VAULT = TMP / "vault"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def session(ended: str, action: str, final: str, rewrites=(), analyses=()) -> dict:
    return {"type": "session", "id": ended[-5:], "started": ended, "ended": ended, "action": action,
            "final_text": final, "analyses": [{"text": a} for a in analyses],
            "rewrites": [{"text": w, "accepted": None} for w in rewrites]}


def write_journal(rows: list[dict]) -> None:
    journal.LOG_DIR.mkdir(parents=True, exist_ok=True)
    for p in journal.LOG_DIR.glob("*.jsonl"):
        p.unlink()
    (journal.LOG_DIR / "2026-10.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


ROWS = [
    session("2026-10-14T09:00:00", "send", "Írj egy PowerShell szkriptet, ami a PDF fájlokat a Dokumentumokba másolja.",
            rewrites=["Írj egy PowerShell 5.1 szkriptet, ami a Letöltések mappából a PDF fájlokat a "
                      "Dokumentumokba másolja, és naplózza a lépéseket."]),
    session("2026-10-15T10:00:00", "paste", "Foglald össze a heti értekezlet jegyzetét a vezetőségnek."),
    session("2026-10-15T11:00:00", "abandon", "", analyses=["Készíts táblázatot a proforma számlák adatairól"]),
    session("2026-10-16T08:00:00", "quit", "Magyarázd el a DCF értékelést számpéldával."),
    session("2026-10-16T09:00:00", "send", "Ez titkos: a fizetésemelésről #privát"),
    session("2026-10-16T10:00:00", "send", "Write a LinkedIn post about our product launch."),
    {"type": "feedback", "session": "x", "rating": "jo", "t": "2026-10-16T10:01:00"},
]


def test_entries() -> None:
    print("Earlier prompts read from the log")
    write_journal(ROWS)
    i18n.set_language("hu")
    got = history.entries()
    bodies = [s.body for _w, s in got]
    titles = [s.title for _w, s in got]
    check("sent, pasted, saved on quit, abandoned and rewritten all show up",
          len(got) == 6, f"{len(got)} items: {titles}")
    check("the #privát prompt is left out", not any("#privát" in b for b in bodies))
    check("newest first", titles[0].startswith("2026-10-16 10:00"), titles[0])
    check("the rewrite is marked", any(t.endswith("· átírás") for t in titles))
    check("the abandoned one with the last analysed text", any("proforma" in b for b in bodies)
          and any(t.endswith("· félbehagyva") for t in titles))
    i18n.set_language("en")
    check("English mark in the English UI", history.entries()[0][1].title.endswith("· sent"))
    i18n.set_language("hu")


def test_merged() -> None:
    print("Manual saves + earlier prompts in one list")
    write_journal(ROWS)
    saved.save(str(VAULT), "Foglald össze a heti értekezlet jegyzetét a vezetőségnek.", None)  # the same as one of the log's lines
    manual = saved.list_all(str(VAULT))
    items = history.merged(manual)
    texts = [" ".join(s.body.split()) for s in items]
    check("identical text only once (the manual save stays)",
          texts.count("Foglald össze a heti értekezlet jegyzetét a vezetőségnek.") == 1
          and any(s.path.suffix == ".md" and "értekezlet" in s.body for s in items))
    check("6 items in total (5 from the log + 1 manual, without the repeat)", len(items) == 6, str(len(items)))


def test_errors() -> None:
    print("Fault tolerance")
    write_journal([])
    check("empty log: empty list", history.entries() == [])
    (journal.LOG_DIR / "2026-09.jsonl").write_bytes(b"\xff\xfe\x00 nem utf-8 \x81\x82")
    check("log file with broken encoding: no crash, empty list", history.entries() == [])
    (journal.LOG_DIR / "2026-09.jsonl").unlink()


def test_panel() -> None:
    print("Saved tab (offscreen panel)")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    import app
    write_journal(ROWS)
    qapp = QApplication.instance() or QApplication([])
    cfg = config.load()
    cfg.update({"vault_path": str(VAULT), "mode": "offline", "complete_mode": "off"})
    p = app.InputPanel(lambda *_a: None, cfg)

    def rows() -> list[tuple[str, bool]]:
        return [(p.saved_list.item(i).text(), bool(p.saved_list.item(i).data(Qt.UserRole)))
                for i in range(p.saved_list.count())]

    p._show_tab(1)
    check("empty prompt: all are shown, even without manual saves", sum(r[1] for r in rows()) == 6,
          f"{sum(r[1] for r in rows())} items")
    p._show_tab(0)
    p.edit.setPlainText("PowerShell szkript kellene a PDF fájlok másolásához")
    p._show_tab(1)
    r = rows()
    shown = [x[0] for x in r if x[1]]
    check("current prompt: only the related earlier ones (the original and its rewrite)",
          len(shown) == 2 and all("PowerShell" in s for s in shown), str([s[:40] for s in shown]))
    check("an information line about the hidden ones", not r[-1][1], r[-1][0][:50])
    p.saved_list.itemClicked.emit(p.saved_list.item(0))
    check("click: loads into the assistant", not p.page_help.isHidden()
          and "PowerShell" in p.edit.toPlainText())
    # many earlier prompts: at most SUGGEST_MAX suggestions
    many = [session(f"2026-10-16T12:{m:02d}:00", "send", f"PowerShell szkript a PDF fájlokhoz, {m}. változat")
            for m in range(30)]
    write_journal(ROWS + many)
    p._show_tab(0)
    p.edit.setPlainText("PowerShell szkript kellene a PDF fájlok másolásához")
    p._show_tab(1)
    shown = [x for x in rows() if x[1]]
    check(f"many related: at most {app.SUGGEST_MAX} suggestions", len(shown) == app.SUGGEST_MAX,
          str(len(shown)))
    check("the log is untouched (read only)", len(journal.read_all()) == len(ROWS) + len(many))
    p.close()
    qapp.processEvents()


def main() -> int:
    test_entries()
    test_merged()
    test_errors()
    test_panel()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
