"""The panel's themes: tokens, selection, live switching and the score display.

Run:
    python tests/test_themes.py

No API calls; the panel is built without a screen (offscreen) with a temporary vault and a
temporary settings file, so the real settings and vault are not touched.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_theme_"))
config.CFG_DIR = TMP / "cfg"                     # the real config.json is left untouched
config.CFG_PATH = config.CFG_DIR / "config.json"

import i18n  # noqa: E402
import theme  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_tokens() -> None:
    print("Tokens")
    keys = set(theme.THEMES["classic"])
    for theme_id, th in theme.THEMES.items():
        check(f"{theme_id}: every token present", set(th) == keys, str(keys ^ set(th)))
        sheet = theme.style_sheet(th)
        check(f"{theme_id}: the style sheet is built", "#card" in sheet and "{th" not in sheet)
        check(f"{theme_id}: has a display name in Hungarian and English",
              all(i18n._S["theme_" + theme_id]))
    check("the order contains every theme", set(theme.ORDER) == set(theme.THEMES))
    check("the default is valid", theme.DEFAULT in theme.THEMES)


def test_resolve() -> None:
    print("Selection")
    for bad in (None, "", "nincs ilyen", 3, ["classic"]):
        check(f"a bad value ({bad!r}) does not crash", theme.resolve(bad) == theme.DEFAULT)
    check("a valid id is kept", theme.resolve("butter_paper") == "butter_paper")
    check("the level is 0 below 30", theme.level_of(10) == 0)
    check("the level is 1 from 87", theme.level_of(100) == 1)
    check("the level is proportional in between", 0.45 < theme.level_of(58.5) < 0.55)
    check("no score: 0", theme.level_of(None) == 0)


def test_panel() -> None:
    print("Panel")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    import app as pb

    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="butter_paper", vault_log=False)
    (TMP / "vault").mkdir(exist_ok=True)
    panel = pb.InputPanel(lambda *_a: None, cfg)
    check("the saved theme applies", theme.current_id() == "butter_paper")

    seen: list[int] = []
    panel.theme_changed.connect(lambda: seen.append(1))
    for theme_id in theme.ORDER:
        panel.apply_theme(theme_id)
        app.processEvents()
        panel.grab()
        check(f"{theme_id}: live switch and painting", theme.current_id() == theme_id)
    check("every switch is signalled", len(seen) == len(theme.ORDER))
    panel.apply_theme("butter_paper")     # "Ghost only" shows the score on a card only (test_ghost_only.py)

    levels: list[float] = []
    cheers: list[int] = []
    panel.level_changed.connect(levels.append)
    panel.cheer.connect(lambda: cheers.append(1))
    scores = {"score": 41, "scores": {"cel": 72, "kontextus": 40, "szerkezet": 65, "konkretsag": 38}}
    better = {"score": 87, "scores": {"cel": 88, "kontextus": 86, "szerkezet": 84, "konkretsag": 90}}
    view = panel.score_view
    view._anim.setDuration(1)

    def settle() -> None:
        for _ in range(20):
            app.processEvents()
        view._anim.stop()
        view._step(1.0)

    panel._render_scores(scores)
    settle()
    check("the score is visible", round(view._shown) == 41 and not view.isHidden())
    check("the first score does not count as an improvement", not cheers)
    panel._render_scores(better)
    settle()
    check("the ghost hops on a higher score", len(cheers) == 1)
    check("the glow follows the score", abs(levels[-1] - theme.level_of(87)) < 0.01)
    panel._render_scores(scores, better)
    settle()
    panel.grab()
    check("the comparison shows the after value", round(view._shown) == 87 and view._before == 41)
    panel._render_scores(None)
    check("without a score the display disappears", view.isHidden())
    check("without a score the glow goes out", levels[-1] == 0)

    dialog = pb.SettingsDialog(cfg, panel.apply_theme)
    idx = dialog.theme_combo.findData("dawn_accent")
    dialog.theme_combo.setCurrentIndex(idx)
    check("the picker switches immediately", theme.current_id() == "dawn_accent")
    panel.apply_theme(cfg["panel_theme"])
    check("without saving the setting does not change", cfg["panel_theme"] == "butter_paper")
    check("the picker lists every theme", dialog.theme_combo.count() == len(theme.ORDER))


if __name__ == "__main__":
    test_tokens()
    test_resolve()
    test_panel()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    sys.exit(1 if FAILS else 0)
