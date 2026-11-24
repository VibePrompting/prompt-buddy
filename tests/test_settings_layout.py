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
PAGES = ("general", "ai", "writing", "vault", "usage")
PLACES = {"ui_lang": "general", "theme_combo": "general", "dark": "general", "glow": "general",
          "bubble": "general", "mode": "ai", "llm": "ai", "key": "ai", "base_url": "ai",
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
    check("five categories in order", names == [i18n.t("s_cat_" + p) for p in PAGES], str(names))
    check("one page per category", dlg.pages.count() == 5)
    heads = [dlg.page_widget(p).findChild(QLabel, "settingsHead") for p in PAGES]
    check("each page has its name as a header",
          [h.text() if h else None for h in heads] == names, str([h.text() if h else None for h in heads]))
    check("opens on General", dlg.current_page() == "general")
    dlg.nav.setCurrentRow(2)
    check("a sidebar row switches the page", dlg.pages.currentIndex() == 2 and dlg.current_page() == "writing")
    wrong = {a: dlg._page_of(getattr(dlg, a)) for a, p in PLACES.items() if dlg._page_of(getattr(dlg, a)) != p}
    check("every setting is on its category's page", not wrong, str(wrong))
    check("the task models are on the AI page", dlg._page_of(dlg.models["analyze_model"]) == "ai")

    i18n.set_language("hu")
    hu = new_dialog()
    check("Hungarian names", hu.nav.item(0).text() == "Általános", hu.nav.item(0).text())
    i18n.set_language("en")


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
    test_advanced_and_size(qapp)
    test_cancel(qapp)
    test_clean_exit()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
