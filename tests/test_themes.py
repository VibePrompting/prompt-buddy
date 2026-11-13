"""A panel témái: tokenek, választás, élő váltás és a pontszám-kijelző.

Futtatás:
    python tests/test_themes.py

API-hívás nincs, a panel képernyő nélkül (offscreen) épül fel ideiglenes vaulttal és ideiglenes
beállításfájllal, így a valódi beállításokhoz és a vaulthoz nem nyúl.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
config.CFG_DIR = TMP / "cfg"                     # a valódi config.json érintetlen marad
config.CFG_PATH = config.CFG_DIR / "config.json"

import i18n  # noqa: E402
import theme  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_tokens() -> None:
    print("Tokenek")
    keys = set(theme.THEMES["classic"])
    for theme_id, th in theme.THEMES.items():
        check(f"{theme_id}: minden token megvan", set(th) == keys, str(keys ^ set(th)))
        sheet = theme.style_sheet(th)
        check(f"{theme_id}: a stíluslap kész", "#card" in sheet and "{th" not in sheet)
        check(f"{theme_id}: van megjelenített neve magyarul és angolul",
              all(i18n._S["theme_" + theme_id]))
    check("a sorrend minden témát tartalmaz", set(theme.ORDER) == set(theme.THEMES))
    check("az alapértelmezett érvényes", theme.DEFAULT in theme.THEMES)


def test_resolve() -> None:
    print("Választás")
    for bad in (None, "", "nincs ilyen", 3, ["classic"]):
        check(f"hibás érték ({bad!r}) nem omlik össze", theme.resolve(bad) == theme.DEFAULT)
    check("érvényes azonosító marad", theme.resolve("butter_paper") == "butter_paper")
    check("a szint 30 alatt 0", theme.level_of(10) == 0)
    check("a szint 87-től 1", theme.level_of(100) == 1)
    check("a szint közben arányos", 0.45 < theme.level_of(58.5) < 0.55)
    check("nincs pontszám: 0", theme.level_of(None) == 0)


def test_panel() -> None:
    print("Panel")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    import app as pb

    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="butter_paper", vault_log=False)
    (TMP / "vault").mkdir(exist_ok=True)
    panel = pb.InputPanel(lambda *_a: None, cfg)
    check("a mentett téma érvényesül", theme.current_id() == "butter_paper")

    seen: list[int] = []
    panel.theme_changed.connect(lambda: seen.append(1))
    for theme_id in theme.ORDER:
        panel.apply_theme(theme_id)
        app.processEvents()
        panel.grab()
        check(f"{theme_id}: élő váltás és kirajzolás", theme.current_id() == theme_id)
    check("minden váltásról szól a jelzés", len(seen) == len(theme.ORDER))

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
    check("a pontszám látszik", round(view._shown) == 41 and not view.isHidden())
    check("az első pontszám nem számít javulásnak", not cheers)
    panel._render_scores(better)
    settle()
    check("a nagyobb pontszámra ugrik a szellem", len(cheers) == 1)
    check("a fény a pontszámot követi", abs(levels[-1] - theme.level_of(87)) < 0.01)
    panel._render_scores(scores, better)
    settle()
    panel.grab()
    check("az összevetés az utána értéket mutatja", round(view._shown) == 87 and view._before == 41)
    panel._render_scores(None)
    check("pontszám nélkül a kijelző eltűnik", view.isHidden())
    check("pontszám nélkül a fény kialszik", levels[-1] == 0)

    dialog = pb.SettingsDialog(cfg, panel.apply_theme)
    idx = dialog.theme_combo.findData("dawn_accent")
    dialog.theme_combo.setCurrentIndex(idx)
    check("a választó azonnal vált", theme.current_id() == "dawn_accent")
    panel.apply_theme(cfg["panel_theme"])
    check("mentés nélkül a beállítás nem változik", cfg["panel_theme"] == "butter_paper")
    check("a választóban minden téma szerepel", dialog.theme_combo.count() == len(theme.ORDER))


if __name__ == "__main__":
    test_tokens()
    test_resolve()
    test_panel()
    print(f"\n{'Minden ellenőrzés sikeres.' if not FAILS else f'{len(FAILS)} hiba: {FAILS}'}")
    sys.exit(1 if FAILS else 0)
