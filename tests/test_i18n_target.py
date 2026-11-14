"""The interface language (Hungarian / English) and the surface profile (mode remembered per surface).

Run:
    python tests/test_i18n_target.py

No API calls; the panel is built without a screen (offscreen) with a temporary vault and a
temporary settings file, so the real settings and vault are not touched.
Exit code: 0 = all checks passed, 1 = at least one failed.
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
config.CFG_DIR = TMP / "cfg"                     # the real config.json is left untouched
config.CFG_PATH = config.CFG_DIR / "config.json"

import i18n  # noqa: E402
import modes  # noqa: E402
from i18n import t  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_table() -> None:
    print("Translation table")
    missing = [k for k, (hu, en) in i18n._S.items() if not hu or not en]
    check("every key has a Hungarian and an English text", not missing, ", ".join(missing))
    bad = []
    for k, (hu, en) in i18n._S.items():
        if set(re.findall(r"{(\w+)", hu)) != set(re.findall(r"{(\w+)", en)):
            bad.append(k)
    check("the placeholders ({name}) match in the two languages", not bad, ", ".join(bad))
    # exception: vault names (Prompt-napló folder, #privát tag) are the same in the English UI
    names = re.compile(r"Prompt-napló|#privát|Nyelv")
    accented = [k for k, (_hu, en) in i18n._S.items()
                if re.search(r"[áéíóöőúüű]", names.sub("", en))]
    check("no Hungarian accents in the English texts", not accented, ", ".join(accented))
    i18n.set_language("en")
    check("English text", t("rewrite") == "Rewrite")
    check("placeholder filled in", t("saved_as", name="x.md") == "Saved: x.md")
    check("English mode name", i18n.mode_title("kodolas", "Kódolás és automatizálás") == "Coding & automation")
    check("own mode keeps its name", i18n.mode_title("sajat", "Saját mód") == "Saját mód")
    i18n.set_language("xx")
    check("unknown language code → English (primary language)", i18n.current() == "en" and t("rewrite") == "Rewrite")
    check("unknown key → the key itself", t("nincs_ilyen") == "nincs_ilyen")
    i18n.set_language("hu")


def test_errors() -> None:
    print("Error messages in the interface language")
    import analyzer
    i18n.set_language("en")
    try:
        analyzer.score("", {"mode": "api"})
        msg = ""
    except analyzer.AnalysisError as exc:
        msg = str(exc)
    check("empty prompt in English", msg == "Empty prompt.", msg)
    i18n.set_language("hu")
    try:
        analyzer.score("", {"mode": "api"})
    except analyzer.AnalysisError as exc:
        msg = str(exc)
    check("empty prompt in Hungarian", msg == "Üres prompt.", msg)


def test_target_note() -> None:
    print("Surface note for the model")
    code = "Claude Code (VS Code)"
    check("Claude Code: agent note after the mode",
          "AGENT" in modes.with_target("MÓDSZÖVEG", code) and
          modes.with_target("MÓDSZÖVEG", code).startswith("MÓDSZÖVEG"))
    check("with an empty mode only the note", modes.with_target("", code) == modes.TARGET_NOTES[code])
    check("no note on the desktop", modes.with_target("X", "Claude desktop") == "X")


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
    check("English button label", panel.rewrite_btn.text() == "Rewrite", panel.rewrite_btn.text())
    check("English tab", panel.tab_help.text() == "Assist")
    check("English level", panel.level_combo.itemText(2) == "Fixes: Clarify", panel.level_combo.itemText(2))
    idx = panel.mode_combo.findData("kodolas")
    check("English mode name in the list", "Coding & automation" in panel.mode_combo.itemText(idx),
          panel.mode_combo.itemText(idx))
    check("English placeholder", panel.edit.placeholderText().startswith("Type your prompt"))

    # switching the language at runtime
    i18n.set_language("hu")
    panel.retranslate()
    check("Hungarian label after switching", panel.rewrite_btn.text() == "Átírás")
    check("Hungarian level after switching", panel.level_combo.itemText(2) == "Javítás: Pontosítás")
    check("Hungarian mode name after switching",
          "Kódolás" in panel.mode_combo.itemText(panel.mode_combo.findData("kodolas")))

    # surface profile
    panel.set_target("Claude desktop")
    check("desktop: General stays", cfg["prompt_mode"] == modes.GENERAL, cfg["prompt_mode"])
    panel.set_target("Claude Code (VS Code)")
    check("Claude Code: Coding mode", cfg["prompt_mode"] == "kodolas", cfg["prompt_mode"])
    check("the status line shows the switch", "Kódolás" in panel.status.text(), panel.status.text())
    check("the model also gets the surface note", "AGENT" in panel._mode_text())
    panel.set_target("Claude desktop")
    check("back to the desktop: General (Coding does not stick)",
          cfg["prompt_mode"] == modes.GENERAL, cfg["prompt_mode"])
    panel._select_mode("elemzes")                 # manual choice on the desktop
    check("the manual choice stays for the desktop",
          cfg["target_modes"].get("Claude desktop") == "elemzes", str(cfg["target_modes"]))
    panel.set_target("Claude Code (VS Code)")
    panel._select_mode("dokumentacio")            # manual choice in Claude Code
    panel.set_target("Claude desktop")
    check("desktop: the manually chosen Analysis", cfg["prompt_mode"] == "elemzes", cfg["prompt_mode"])
    panel.set_target("Claude Code (VS Code)")
    check("Claude Code: the manually chosen Documentation (not the default Coding)",
          cfg["prompt_mode"] == "dokumentacio", cfg["prompt_mode"])
    check("the setting was saved to the file",
          config.load().get("target_modes", {}).get("Claude Code (VS Code)") == "dokumentacio")

    # project card pb_mod: overrides the surface and is not remembered as the surface's mode
    proj = "Teszt projekt"
    card = modes.vault.project_card(str(vault_dir), proj)
    card.parent.mkdir(parents=True, exist_ok=True)
    card.write_text("---\npb_mod: marketing\n---\n# Teszt\n", encoding="utf-8")
    panel.set_target("Claude desktop")
    panel.set_project(proj)
    check("project card: Marketing", cfg["prompt_mode"] == "marketing", cfg["prompt_mode"])
    panel.set_target("Claude Code (VS Code)")
    check("under a project with a card the surface does not switch the mode",
          cfg["prompt_mode"] == "marketing", cfg["prompt_mode"])
    check("the project's mode did not overwrite the desktop's memory",
          cfg["target_modes"].get("Claude desktop") == "elemzes", str(cfg["target_modes"]))
    panel.set_project("")
    panel.set_target("Claude desktop")
    check("without a project back to the desktop's own mode",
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
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
