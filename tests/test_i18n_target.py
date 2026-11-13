"""A felület nyelve (magyar / angol) és a felület-profil (felületenként megjegyzett mód).

Futtatás:
    python tests/test_i18n_target.py

API-hívás nincs, a panel képernyő nélkül (offscreen) épül fel ideiglenes vaulttal és ideiglenes
beállításfájllal, így a valódi beállításokhoz és a vaulthoz nem nyúl.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_i18n_"))
config.CFG_DIR = TMP / "cfg"                     # a valódi config.json érintetlen marad
config.CFG_PATH = config.CFG_DIR / "config.json"

import i18n  # noqa: E402
import modes  # noqa: E402
from i18n import t  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_table() -> None:
    print("Fordítási tábla")
    missing = [k for k, (hu, en) in i18n._S.items() if not hu or not en]
    check("minden kulcsnak van magyar és angol szövege", not missing, ", ".join(missing))
    bad = []
    for k, (hu, en) in i18n._S.items():
        if set(re.findall(r"{(\w+)", hu)) != set(re.findall(r"{(\w+)", en)):
            bad.append(k)
    check("a helyőrzők ({név}) a két nyelvben egyeznek", not bad, ", ".join(bad))
    # kivétel: a vaultbeli nevek (Prompt-napló mappa, #privát címke) az angol felületen is ezek
    names = re.compile(r"Prompt-napló|#privát|Nyelv")
    accented = [k for k, (_hu, en) in i18n._S.items()
                if re.search(r"[áéíóöőúüű]", names.sub("", en))]
    check("az angol szövegekben nincs magyar ékezet", not accented, ", ".join(accented))
    i18n.set_language("en")
    check("angol szöveg", t("rewrite") == "Rewrite")
    check("helyőrző kitöltése", t("saved_as", name="x.md") == "Saved: x.md")
    check("angol módnév", i18n.mode_title("kodolas", "Kódolás és automatizálás") == "Coding & automation")
    check("saját mód neve marad", i18n.mode_title("sajat", "Saját mód") == "Saját mód")
    i18n.set_language("xx")
    check("ismeretlen nyelvkód → angol (elsődleges nyelv)", i18n.current() == "en" and t("rewrite") == "Rewrite")
    check("ismeretlen kulcs → maga a kulcs", t("nincs_ilyen") == "nincs_ilyen")
    i18n.set_language("hu")


def test_errors() -> None:
    print("Hibaüzenetek a felület nyelvén")
    import analyzer
    i18n.set_language("en")
    try:
        analyzer.score("", {"mode": "api"})
        msg = ""
    except analyzer.AnalysisError as exc:
        msg = str(exc)
    check("üres prompt angolul", msg == "Empty prompt.", msg)
    i18n.set_language("hu")
    try:
        analyzer.score("", {"mode": "api"})
    except analyzer.AnalysisError as exc:
        msg = str(exc)
    check("üres prompt magyarul", msg == "Üres prompt.", msg)


def test_target_note() -> None:
    print("Felület-megjegyzés a modellnek")
    code = "Claude Code (VS Code)"
    check("Claude Code: ágens-megjegyzés a mód után",
          "ÁGENS" in modes.with_target("MÓDSZÖVEG", code) and
          modes.with_target("MÓDSZÖVEG", code).startswith("MÓDSZÖVEG"))
    check("üres módnál csak a megjegyzés", modes.with_target("", code) == modes.TARGET_NOTES[code])
    check("desktopon nincs megjegyzés", modes.with_target("X", "Claude desktop") == "X")


def test_panel() -> None:
    print("Panel (offscreen)")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    vault_dir = TMP / "vault"
    vault_dir.mkdir()
    cfg = config.load()
    cfg.update({"vault_path": str(vault_dir), "mode": "offline", "complete_mode": "off",
                "ui_lang": "en", "prompt_mode": modes.GENERAL, "target_modes": {}})
    i18n.set_language("en")
    panel = app.InputPanel(lambda *_a: None, cfg)
    check("angol gombfelirat", panel.rewrite_btn.text() == "Rewrite", panel.rewrite_btn.text())
    check("angol fül", panel.tab_help.text() == "Assist")
    check("angol szint", panel.level_combo.itemText(2) == "Fixes: Clarify", panel.level_combo.itemText(2))
    idx = panel.mode_combo.findData("kodolas")
    check("angol módnév a listában", "Coding & automation" in panel.mode_combo.itemText(idx),
          panel.mode_combo.itemText(idx))
    check("angol helyőrző", panel.edit.placeholderText().startswith("Type your prompt"))

    # nyelvváltás futás közben
    i18n.set_language("hu")
    panel.retranslate()
    check("váltás után magyar felirat", panel.rewrite_btn.text() == "Átírás")
    check("váltás után magyar szint", panel.level_combo.itemText(2) == "Javítás: Pontosítás")
    check("váltás után magyar módnév",
          "Kódolás" in panel.mode_combo.itemText(panel.mode_combo.findData("kodolas")))

    # felület-profil
    panel.set_target("Claude desktop")
    check("desktop: marad az Általános", cfg["prompt_mode"] == modes.GENERAL, cfg["prompt_mode"])
    panel.set_target("Claude Code (VS Code)")
    check("Claude Code: Kódolás mód", cfg["prompt_mode"] == "kodolas", cfg["prompt_mode"])
    check("állapotsor jelzi a váltást", "Kódolás" in panel.status.text(), panel.status.text())
    check("a modell a felület-megjegyzést is megkapja", "ÁGENS" in panel._mode_text())
    panel.set_target("Claude desktop")
    check("vissza a desktopra: Általános (nem ragad át a Kódolás)",
          cfg["prompt_mode"] == modes.GENERAL, cfg["prompt_mode"])
    panel._select_mode("elemzes")                 # kézi választás a desktopon
    check("kézi választás megmarad a desktophoz",
          cfg["target_modes"].get("Claude desktop") == "elemzes", str(cfg["target_modes"]))
    panel.set_target("Claude Code (VS Code)")
    panel._select_mode("dokumentacio")            # kézi választás Claude Code-ban
    panel.set_target("Claude desktop")
    check("desktop: a kézzel választott Elemzés", cfg["prompt_mode"] == "elemzes", cfg["prompt_mode"])
    panel.set_target("Claude Code (VS Code)")
    check("Claude Code: a kézzel választott Dokumentáció (nem az alap Kódolás)",
          cfg["prompt_mode"] == "dokumentacio", cfg["prompt_mode"])
    check("a beállítás fájlba mentődött",
          config.load().get("target_modes", {}).get("Claude Code (VS Code)") == "dokumentacio")

    # projektkártya pb_mod: felülírja a felületet, és nem a felület módjaként jegyződik meg
    proj = "Teszt projekt"
    card = modes.vault.project_card(str(vault_dir), proj)
    card.parent.mkdir(parents=True, exist_ok=True)
    card.write_text("---\npb_mod: marketing\n---\n# Teszt\n", encoding="utf-8")
    panel.set_target("Claude desktop")
    panel.set_project(proj)
    check("projektkártya: Marketing", cfg["prompt_mode"] == "marketing", cfg["prompt_mode"])
    panel.set_target("Claude Code (VS Code)")
    check("projektkártyás projekt alatt a felület nem vált módot",
          cfg["prompt_mode"] == "marketing", cfg["prompt_mode"])
    check("a projekt módja nem írta felül a desktop emlékét",
          cfg["target_modes"].get("Claude desktop") == "elemzes", str(cfg["target_modes"]))
    panel.set_project("")
    panel.set_target("Claude desktop")
    check("projekt nélkül vissza a desktop saját módjára",
          cfg["prompt_mode"] == "elemzes", cfg["prompt_mode"])
    panel.close()
    qapp.processEvents()


def main() -> int:
    test_table()
    test_errors()
    test_target_note()
    test_panel()
    print()
    if FAILS:
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print("Minden ellenőrzés sikeres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
