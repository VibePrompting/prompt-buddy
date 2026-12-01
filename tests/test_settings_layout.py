"""Settings window layout: categories in a sidebar, one page each, Advanced, Save and Cancel.

Run:
    python tests/test_settings_layout.py

No API calls: the dialog is built without a screen (offscreen) with temporary settings and a fake
keyring. Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_settings_layout_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
KEYS: dict[tuple[str, str], str] = {}
_kr = types.ModuleType("keyring")
_kr.get_password = lambda s, u: KEYS.get((s, u))
_kr.set_password = lambda s, u, p: KEYS.__setitem__((s, u), p)
_kr.delete_password = lambda s, u: KEYS.pop((s, u), None)
sys.modules["keyring"] = _kr
for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(var, None)

from PySide6.QtCore import QSize, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea  # noqa: E402

import app  # noqa: E402
import i18n  # noqa: E402

FAILS: list[str] = []
PAGES = ("general", "ghost", "ai", "writing", "vault", "usage")
PLACES = {"ui_lang": "general", "theme_combo": "general", "dark": "general", "glow": "general",
          "bubble": "general", "ghost_motion": "ghost", "ghost_score": "ghost", "ghost_corner": "ghost",
          "ghost_preview": "ghost", "mode": "ai", "llm": "ai", "key": "ai", "base_url": "ai",
          "llm_test": "ai", "llm_status": "ai", "provider": "ai", "jev_key": "ai", "jev_test": "ai",
          "complete": "writing", "next_suggest": "writing", "spelling": "writing",
          "recommend": "writing", "auto_keywords": "writing", "vault": "vault", "vault_log": "vault"}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def new_cfg(**kw) -> dict:
    return {**config.DEFAULTS, "vault_path": str(TMP / "vault"), **kw}


def new_dialog(cfg=None, page="general"):
    app.SettingsDialog._last_page = page
    return app.SettingsDialog(cfg or new_cfg())


def test_layout(qapp) -> None:
    print("Sidebar and pages")
    dlg = new_dialog()
    names = [dlg.nav.item(i).text() for i in range(dlg.nav.count())]
    check("six categories in order", names == [i18n.t("s_cat_" + p) for p in PAGES], str(names))
    check("one page per category", dlg.pages.count() == 6)
    heads = [dlg.page_widget(p).findChild(QLabel, "settingsHead") for p in PAGES]
    check("each page has its name as a header",
          [h.text() if h else None for h in heads] == names, str([h.text() if h else None for h in heads]))
    check("opens on General", dlg.current_page() == "general")
    dlg.nav.setCurrentRow(3)
    check("a sidebar row switches the page", dlg.pages.currentIndex() == 3 and dlg.current_page() == "writing")
    wrong = {a: dlg._page_of(getattr(dlg, a)) for a, p in PLACES.items() if dlg._page_of(getattr(dlg, a)) != p}
    check("every setting is on its category's page", not wrong, str(wrong))
    check("the task models are on the AI page", dlg._page_of(dlg.models["analyze_model"]) == "ai")

    i18n.set_language("hu")
    hu = new_dialog()
    check("Hungarian names", hu.nav.item(0).text() == "Általános" and hu.nav.item(1).text() == "Szellem",
          hu.nav.item(1).text())
    i18n.set_language("en")


def chosen(group) -> str:
    b = group.checkedButton()
    return b.property("ghost_id") if b else ""


def test_ghost_page(qapp) -> None:
    print("The Ghost page")
    cfg = new_cfg()
    dlg = new_dialog(cfg)
    buttons = dlg.ghost_colors.buttons() + dlg.ghost_size.buttons() + list(dlg.ghost_try.values())
    check("every ghost control is on the Ghost page", all(dlg._page_of(b) == "ghost" for b in buttons))
    check("nine colours, theme first", [b.property("ghost_id") for b in dlg.ghost_colors.buttons()]
          == list(app.ghost.COLOR_IDS))
    check("defaults shown", (chosen(dlg.ghost_colors), chosen(dlg.ghost_size), dlg.ghost_motion.currentData(),
                             dlg.ghost_score.currentData(), dlg.ghost_corner.currentData())
          == ("theme", "s", "lively", True, "left"))
    lav = next(b for b in dlg.ghost_colors.buttons() if b.property("ghost_id") == "lavender")
    lav.click()
    check("a colour updates the preview", dlg.ghost_preview._settings["color"] == "lavender")
    next(b for b in dlg.ghost_size.buttons() if b.property("ghost_id") == "m").click()
    dlg.ghost_motion.setCurrentIndex(dlg.ghost_motion.findData("calm"))
    dlg.ghost_score.setCurrentIndex(dlg.ghost_score.findData(False))
    dlg.ghost_corner.setCurrentIndex(dlg.ghost_corner.findData("right"))
    check("the preview follows every choice", dlg.ghost_preview._settings ==
          {"color": "lavender", "size": "m", "motion": "calm", "score_color": False, "corner": "right"},
          str(dlg.ghost_preview._settings))
    dlg.ghost_try["flip"].click()
    check("the Flip button plays it in the preview", dlg.ghost_preview._brain.action == "flip")
    dlg._save()
    saved = {k: cfg.get(k) for k in ("ghost_color", "ghost_size", "ghost_motion", "ghost_score_color",
                                     "ghost_corner")}
    check("saved", saved == {"ghost_color": "lavender", "ghost_size": "m", "ghost_motion": "calm",
                             "ghost_score_color": False, "ghost_corner": "right"}, str(saved))
    again = new_dialog(cfg)
    check("reopened: kept", (chosen(again.ghost_colors), chosen(again.ghost_size),
                             again.ghost_motion.currentData(), again.ghost_score.currentData(),
                             again.ghost_corner.currentData()) == ("lavender", "m", "calm", False, "right"))
    bad = new_dialog(new_cfg(ghost_color="red", ghost_size="xl"))
    check("a wrong value shows the default", (chosen(bad.ghost_colors), chosen(bad.ghost_size)) == ("theme", "s"))


def test_advanced_and_size(qapp) -> None:
    print("Advanced and size")
    dlg = new_dialog()
    check("Advanced is closed by default", dlg.advanced.isHidden() and not dlg.advanced_btn.isChecked())
    dlg.show()
    qapp.processEvents()
    check("the minimum size", dlg.minimumSize() == QSize(680, 460), str(dlg.minimumSize()))
    check("opens at 760×520", dlg.size() == QSize(760, 520), str(dlg.size()))
    dlg.show_page("ai")
    dlg.advanced_btn.setChecked(True)
    qapp.processEvents()
    check("Advanced opens", not dlg.advanced.isHidden())
    check("opening Advanced does not grow the window", dlg.size() == QSize(760, 520), str(dlg.size()))
    areas = [dlg.pages.widget(i) for i in range(dlg.pages.count())]
    check("pages scroll vertically only, content fits the width",
          all(isinstance(a, QScrollArea) and a.widgetResizable()
              and a.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff for a in areas))
    dlg.close()


def test_cancel(qapp) -> None:
    print("Cancel and the last page")
    before = config.load()
    dlg = new_dialog()
    dlg.next_suggest.setCurrentIndex(dlg.next_suggest.findData(not before.get("next_suggest", True)))
    dlg.show_page("vault")
    dlg.cancel_btn.click()
    check("Cancel closes without saving", dlg.result() == 0 and config.load() == before)
    again = app.SettingsDialog(new_cfg())
    check("reopens on the last page shown", again.current_page() == "vault", again.current_page())


def test_fits_minimum(qapp) -> None:
    """Review fix: at the minimum size every page's content fits its width (no bar, nothing cut off).
    Measured with the real Windows fonts in a child process (the offscreen fonts are about twice as
    wide); the dialog is laid out but never shown."""
    import json
    import subprocess
    print("Fits at the minimum size")
    root = str(Path(__file__).resolve().parent.parent)
    res = subprocess.run([sys.executable, "-c", FIT_CHILD, root], capture_output=True, text=True,
                         encoding="utf-8", timeout=120)
    try:
        over = json.loads(res.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        check("the fit measurement ran", False, res.stderr[-300:])
        return
    for lang in ("hu", "en"):
        check(f"every page fits at the minimum width ({lang})", not over[lang], str(over[lang]))


FIT_CHILD = """
import json, os, sys, tempfile
from pathlib import Path
os.environ.pop("QT_QPA_PLATFORM", None)          # the real platform: real font widths
sys.path.insert(0, sys.argv[1])
import config
tmp = Path(tempfile.mkdtemp(prefix="pb_settings_fit_"))
config.CFG_DIR = tmp / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
from PySide6.QtWidgets import QApplication
import app, i18n
qa = QApplication([])
out = {}
for lang in ("hu", "en"):
    i18n.set_language(lang)
    dlg = app.SettingsDialog({**config.DEFAULTS, "vault_path": str(tmp / "v")})
    dlg.advanced_btn.setChecked(True)
    dlg.resize(dlg.minimumSize())
    over = {}
    for i, pid in enumerate(dlg.PAGES):
        dlg.show_page(pid)
        dlg.layout().activate()
        area = dlg.pages.widget(i)
        room = dlg.pages.width() - area.verticalScrollBar().sizeHint().width()
        need = area.widget().minimumSizeHint().width()
        if need > room:
            over[pid] = [need, room]
    out[lang] = over
    del dlg
print(json.dumps(out))
"""


def test_enter_does_not_save(qapp) -> None:
    """Review fix: Enter in a text field does not save and close the dialog (it did not before)."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    print("Enter in a field")
    cfg = new_cfg()
    dlg = new_dialog(cfg)
    dlg.show()
    dlg.show_page("vault")
    dlg.vault.setFocus()
    qapp.processEvents()
    QApplication.sendEvent(dlg.vault, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    qapp.processEvents()
    check("Enter in the vault field keeps the dialog open", dlg.isVisible() and dlg.result() == 0)
    dlg.close()


def test_polish(qapp) -> None:
    """The deferred minors of the redesign review."""
    import theme

    print("Polish")
    dlg = new_dialog()
    # Tab order: from the sidebar into the page's fields first, the buttons after them
    w, chain = dlg.nav.nextInFocusChain(), []
    while w is not dlg.nav and len(chain) < 200:
        if w.focusPolicy() & Qt.TabFocus:
            chain.append(w)
        w = w.nextInFocusChain()
    first = chain[0] if chain else None
    check("Tab from the sidebar goes to a page field, not to the buttons",
          first is not None and first not in (dlg.cancel_btn,) and not isinstance(first, QScrollArea)
          and dlg._page_of(first) != "", type(first).__name__)
    check("Cancel and Save come after the fields",
          chain.index(dlg.cancel_btn) > chain.index(dlg.ui_lang), str([type(c).__name__ for c in chain[:6]]))
    from PySide6.QtWidgets import QFormLayout
    wrapped = [f.itemAt(r, QFormLayout.LabelRole).widget().text()
               for f in dlg.forms.values() for r in range(f.rowCount())
               if f.itemAt(r, QFormLayout.LabelRole) is not None
               and isinstance(f.itemAt(r, QFormLayout.LabelRole).widget(), QLabel)
               and f.itemAt(r, QFormLayout.LabelRole).widget().wordWrap()]
    check("row labels stay on one line (a narrow window moves the field under them instead)",
          not wrapped, str(wrapped[:3]))
    areas = [dlg.pages.widget(i) for i in range(dlg.pages.count())]
    check("the page scroll areas are not Tab stops", all(a.focusPolicy() == Qt.NoFocus for a in areas))
    # light mode: the dialog keeps the system look, the sidebar gets its own spacing
    check("light mode: the dialog has no sheet, the sidebar is padded",
          dlg.styleSheet() == "" and "padding" in dlg.nav.styleSheet(), dlg.nav.styleSheet()[:60])
    theme.set_dark(True)
    try:
        dark = new_dialog()
        check("dark mode styles the scroll bars", "QScrollBar" in dark.styleSheet())
        check("dark mode: the sidebar follows the dialog sheet", dark.nav.styleSheet() == "")
    finally:
        theme.set_dark(False)


def test_read_folders(qapp) -> None:
    print("Folders Prompt Buddy may read")
    vault_dir = TMP / "vault"
    for name in ("10 Webshop", "40 Pénzügyek", "70 Privát"):
        (vault_dir / name).mkdir(parents=True, exist_ok=True)
    cfg = new_cfg()
    dlg = new_dialog(cfg)
    lst = dlg.read_folders
    names = [lst.item(i).text() for i in range(lst.count())]
    check("on the Vault page", dlg._page_of(lst) == "vault")
    check("the vault's top-level folders are listed", all(n in names for n in ("10 Webshop", "40 Pénzügyek", "70 Privát")),
          str(names))
    check("none is ticked by default", all(lst.item(i).checkState() == Qt.Unchecked for i in range(lst.count())))
    for i in range(lst.count()):
        if lst.item(i).text() in ("40 Pénzügyek", "10 Webshop"):
            lst.item(i).setCheckState(Qt.Checked)
    dlg._save()
    check("the ticked folders are saved, sorted", cfg.get("vault_read_folders") == ["10 Webshop", "40 Pénzügyek"],
          str(cfg.get("vault_read_folders")))
    again = new_dialog(cfg)
    ticked = [again.read_folders.item(i).text() for i in range(again.read_folders.count())
              if again.read_folders.item(i).checkState() == Qt.Checked]
    check("reopened: the same folders are ticked", ticked == ["10 Webshop", "40 Pénzügyek"], str(ticked))
    cfg["vault_read_folders"] = ["10 Webshop", "99 Gone"]
    gone = new_dialog(cfg)
    listed = [gone.read_folders.item(i).text() for i in range(gone.read_folders.count())]
    gone._save()
    check("a folder that no longer exists is not listed and is dropped on save",
          "99 Gone" not in listed and cfg["vault_read_folders"] == ["10 Webshop"], str(cfg["vault_read_folders"]))
    other = TMP / "other_vault"
    (other / "Másik").mkdir(parents=True, exist_ok=True)
    dlg = new_dialog(new_cfg())
    dlg.vault.setText(str(other))
    dlg.vault.editingFinished.emit()
    listed = [dlg.read_folders.item(i).text() for i in range(dlg.read_folders.count())]
    check("another vault path lists that vault's folders", listed == ["Másik"], str(listed))


def test_vault_finder(qapp) -> None:
    print("Finding notes (local / AI when unsure)")
    cfg = new_cfg()
    dlg = new_dialog(cfg)
    combo = dlg.vault_finder
    check("on the Vault page", dlg._page_of(combo) == "vault")
    check("default: local search only", combo.currentData() == "local")
    check("two choices", [combo.itemData(i) for i in range(combo.count())] == ["local", "ai"])
    combo.setCurrentIndex(1)
    dlg._save()
    check("saved", cfg.get("vault_finder") == "ai", str(cfg.get("vault_finder")))
    check("reopened: kept", new_dialog(cfg).vault_finder.currentData() == "ai")
    cfg["vault_finder"] = "nonsense"
    check("a wrong value shows local", new_dialog(cfg).vault_finder.currentData() == "local")


def test_save_errors(qapp) -> None:
    print("A save error shows its page")
    KEYS.clear()
    dlg = new_dialog(new_cfg())
    dlg.llm.setCurrentIndex(dlg.llm.findData("openai"))
    dlg.show_page("general")
    dlg._save()
    check("OpenAI without a key: the AI page", dlg.current_page() == "ai" and dlg.result() == 0,
          dlg.current_page())

    dlg = new_dialog(new_cfg())
    dlg.provider.setCurrentIndex(dlg.provider.findData("jev"))
    dlg.show_page("general")
    dlg._save()
    check("Jev without a key: the AI page with Advanced open",
          dlg.current_page() == "ai" and dlg.advanced_btn.isChecked() and not dlg.advanced.isHidden(),
          f"{dlg.current_page()} {dlg.advanced_btn.isChecked()}")

    real_ensure = app.vault.ensure

    def bad_vault(_path):
        raise OSError("x")
    app.vault.ensure = bad_vault
    try:
        dlg = new_dialog(new_cfg())
        dlg.show_page("general")
        dlg._save()
        check("a vault that cannot be created: the Vault page", dlg.current_page() == "vault"
              and dlg.result() == 0, dlg.current_page())
    finally:
        app.vault.ensure = real_ensure

    real_set = app.config.set_api_key

    def bad_store(*_a, **_k):
        raise RuntimeError("store")
    app.config.set_api_key = bad_store
    try:
        dlg = new_dialog(new_cfg())
        dlg.key.setText("sk-ant-typed-000")
        dlg.show_page("writing")
        dlg._save()
        check("a key that cannot be stored: the AI page", dlg.current_page() == "ai", dlg.current_page())
    finally:
        app.config.set_api_key = real_set


def test_dark(qapp) -> None:
    print("Dark mode")
    import theme
    check("the dark sheet styles the sidebar", "#settingsNav" in theme.dialog_sheet(theme.current()))
    dlg = new_dialog()
    check("light mode keeps the system look", dlg.styleSheet() == "")
    theme.set_dark(True)
    try:
        dlg = new_dialog()
        check("a dialog opened in dark mode styles its sidebar", "#settingsNav" in dlg.styleSheet())
        theme.set_dark(False)
        dlg2 = new_dialog()
        theme.set_dark(True)
        dlg2._restyle()
        check("switching to dark while open restyles the sidebar", "#settingsNav" in dlg2.styleSheet())
    finally:
        theme.set_dark(False)


CHILD = """
import os, sys, tempfile
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, sys.argv[1])
import config
tmp = Path(tempfile.mkdtemp(prefix="pb_settings_exit_"))
config.CFG_DIR = tmp / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
from PySide6.QtWidgets import QApplication
import app
qa = QApplication([])
for _ in range(3):
    dlg = app.SettingsDialog({**config.DEFAULTS, "vault_path": str(tmp / "v")})
    del dlg
"""


def test_clean_exit() -> None:
    """Built bottom-up, the dialog crashed the process at exit about every second run
    (a widget owned by both Python and Qt). A child process builds and drops it a few times."""
    import subprocess
    print("Clean exit")
    root = str(Path(__file__).resolve().parent.parent)
    codes = [subprocess.run([sys.executable, "-c", CHILD, root], capture_output=True, timeout=120).returncode
             for _ in range(4)]
    check("building and dropping the dialog never crashes the process", codes == [0] * 4, str(codes))


def main() -> int:
    qapp = QApplication.instance() or QApplication([])
    i18n.set_language("en")
    test_layout(qapp)
    test_ghost_page(qapp)
    test_advanced_and_size(qapp)
    test_cancel(qapp)
    test_fits_minimum(qapp)
    test_enter_does_not_save(qapp)
    test_polish(qapp)
    test_read_folders(qapp)
    test_vault_finder(qapp)
    test_save_errors(qapp)
    test_dark(qapp)
    test_clean_exit()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
