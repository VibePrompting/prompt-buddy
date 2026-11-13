"""Az irányított kártya (Tiszta kártya, Hajnali keret, Beszélő szellem): lépések és billentyűk.

Futtatás:
    python tests/test_guided_card.py [képek mappája]

API-hívás nincs (offline mód), a panel képernyő nélkül (offscreen) épül fel ideiglenes vaulttal és
beállításfájllal. Ha megadsz egy mappát, minden kártya minden lépéséről kép készül oda.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_guided_"))
config.CFG_DIR = TMP / "cfg"                     # a valódi config.json érintetlen marad
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import guide  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import theme  # noqa: E402

journal.LOG_DIR = TMP / "log"                    # a valódi napló érintetlen marad
FAILS: list[str] = []
GUIDED = ("clean_card", "dawn_frame", "talking_ghost")
TEXT = "Javítsd ki a hibát a parserben"
SCORES = {"score": 41, "scores": {"cel": 72, "kontextus": 40, "szerkezet": 65, "konkretsag": 38}}
BEST = {"score": 87, "scores": {"cel": 88, "kontextus": 86, "szerkezet": 84, "konkretsag": 90}}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_next_step() -> None:
    print("A lépések sorrendje")
    args = dict(has_text=True, ghost=True, edits=True, question=True, busy=True, score=90)
    check("üres szöveg: nincs lépés", guide.next_step(**{**args, "has_text": False}) == guide.IDLE)
    check("előbb a mondat befejezése", guide.next_step(**args) == guide.GHOST)
    args["ghost"] = False
    check("aztán a pontosítás", guide.next_step(**args) == guide.FIX)
    args["edits"] = False
    check("aztán a kérdés", guide.next_step(**args) == guide.QUESTION)
    args["question"] = False
    check("elemzés közben még nem hív küldésre", guide.next_step(**args) == guide.BUSY)
    args["busy"] = False
    check("jó pontszámnál küldésre kész", guide.next_step(**args) == guide.READY)
    check("gyenge pontszámnál csak küldés", guide.next_step(**{**args, "score": 40}) == guide.SEND)
    check("pontszám nélkül nincs küldésre hívás", guide.next_step(**{**args, "score": None}) == guide.IDLE)


def press(panel, key, mods=Qt.NoModifier) -> bool:
    """A szövegmező eseményszűrőjén át, mintha leütötték volna; True, ha a panel lekezelte."""
    return panel.eventFilter(panel.edit, QKeyEvent(QEvent.KeyPress, key, mods))


def question(multi: bool = False) -> dict:
    return {"id": "q", "question": "Mi maradjon változatlan?", "why": "",
            "options": ["Publikus API", "Kimeneti formátum"], "multi": multi,
            "sel": [], "own": "", "mindegy": False}


def fix() -> dict:
    return {"op": "append", "find": "", "replace": "Írj tesztet is.", "reason": "ellenőrizhető",
            "category": "ellenorzes"}


def settle(app) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        app.processEvents()
        if not any(w.isRunning() for w in fix_workers):
            break
    app.processEvents()


fix_workers: list = []


def test_flow(app, pb, shots: Path | None) -> None:
    for theme_id in GUIDED:
        print(f"{theme_id}: a teljes kör")
        (TMP / "vault").mkdir(exist_ok=True)
        cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme=theme_id,
                   vault_log=False, mode="offline", complete_mode="off")
        sent: list[tuple[str, bool]] = []
        panel = pb.InputPanel(lambda text, send: sent.append((text, send)), cfg)
        panel.timer.setInterval(10 ** 6)         # az elemzést a teszt adja, nem az offline szál
        panel.timer.start = lambda *_a: None
        panel.cover(640, 90)
        panel.show()
        panel.edit.setFocus()
        view = panel.score_view
        view._anim.setDuration(1)

        def shot(name: str) -> None:
            if view._target is not None:     # a számláló animáció végállapota látszódjon
                view._anim.stop()
                view._step(1.0)
            panel._do_relayout()
            app.processEvents()
            if shots:
                panel.grab().save(str(shots / f"{theme_id}-{name}.png"))

        check("az irányított elrendezés él", panel._guided and panel.head.isVisibleTo(panel)
              and panel.bottom.isHidden())
        shot("1-ures")
        check("üresen a Tab a szokásos marad", not press(panel, Qt.Key_Tab))

        panel.edit.setPlainText(TEXT)
        cur = panel.edit.textCursor()
        cur.movePosition(QTextCursor.End)
        panel.edit.setTextCursor(cur)
        panel._render_scores(SCORES)
        panel._scores = SCORES
        settle(app)
        view._anim.stop()
        view._step(1.0)
        check("a pontszám a fejlécben látszik", panel.score_chip.number.text() == "41")
        check("a sávok alapból csukva", view.isHidden())
        panel._toggle_score()
        check("kattintásra lenyílnak", not view.isHidden())
        shot("2-savok")
        panel._toggle_score()

        panel.edit.set_ghost(" és gyorsítsd fel.")
        panel._ghost_base = panel.edit.toPlainText()
        panel._render_guide()
        check("ghost: a mondat befejezése a lépés", panel._current_step() == guide.GHOST)
        shot("3-ghost")
        check("a Ctrl+→ egy szót fogad el", press(panel, Qt.Key_Right, Qt.ControlModifier)
              and panel.edit.toPlainText() == TEXT + " és")
        panel.edit.set_ghost(" gyorsítsd fel.")
        panel._ghost_base = panel.edit.toPlainText()
        panel._last_tab = 0.0
        check("egy Tab a következő szót", press(panel, Qt.Key_Tab)
              and panel.edit.toPlainText() == TEXT + " és gyorsítsd")
        panel.edit.set_ghost(" fel.")            # a teszt kikapcsolta az újrajóslást, ezért kézzel
        panel._ghost_base = panel.edit.toPlainText()
        check("a gyors második Tab az egészet", press(panel, Qt.Key_Tab)
              and panel.edit.toPlainText() == TEXT + " és gyorsítsd fel.")
        panel.edit.set_ghost(" még valami")
        panel._ghost_base = panel.edit.toPlainText()
        check("a Shift+Tab eltünteti a ghostot", press(panel, Qt.Key_Backtab) and not panel.edit.ghost())

        doc_text = panel.edit.toPlainText()
        c = QTextCursor(panel.edit.document())
        c.setPosition(doc_text.index("a hibát"))
        c.setPosition(doc_text.index("a hibát") + len("a hibát a parserben"), QTextCursor.KeepAnchor)
        panel._edits = [{"op": "replace", "find": "a hibát a parserben",
                         "replace": "a null-ellenőrzést a parser.py fájlban", "reason": "konkrétabb",
                         "category": "konkretsag", "cur": c}, fix(), {**fix(), "replace": "Elvetendő."}]
        panel._render_fixes()
        panel._render_guide()
        check("pontosítás: a lépés-sáv mutatja, nem a régi buborék",
              panel._current_step() == guide.FIX and panel.tip.isHidden())
        shot("4-javitas")
        panel._last_tab = time.monotonic()       # épp most fogyott el a ghost egy Tabbal
        check("a dupla Tab másodikja nem fogadja el a javítást", press(panel, Qt.Key_Tab)
              and len(panel._edits) == 3)
        check("a Tab elfogadja", press(panel, Qt.Key_Tab) and "null-ellenőrzést" in panel.edit.toPlainText())
        press(panel, Qt.Key_Tab)
        check("a hozzáfűzés is bekerül", "Írj tesztet is." in panel.edit.toPlainText())
        press(panel, Qt.Key_Backtab)
        check("a Shift+Tab elveti", "Elvetendő." not in panel.edit.toPlainText() and not panel._edits)

        panel._qs = [question(), question(multi=True) | {"question": "Melyik fájlok?"},
                     question() | {"question": "Átugrandó?"}, question() | {"question": "Saját?"}]
        panel._show_questions()
        panel._render_guide()
        check("kérdés: egyszerre csak egy", panel._current_step() == guide.QUESTION
              and panel.guide.question.text() == "Mi maradjon változatlan?")
        check("a régi kérdéslista rejtve marad", panel.questions.isHidden() and panel.q_toggle.isHidden())
        shot("5-kerdes")
        before = panel.edit.toPlainText()
        check("az Alt+1 válaszol", press(panel, Qt.Key_1, Qt.AltModifier)
              and panel._qs[0]["sel"] == ["Publikus API"])
        check("rögtön a következő kérdés jön", panel._current_question() is panel._qs[1])
        fix_workers[:] = list(panel._workers)
        settle(app)
        app.processEvents()
        after = panel.edit.toPlainText()
        check("a válasz a prompt végére kerül", after.startswith(before) and "Publikus API" in after, after[-60:])

        panel._guide_pick(0)
        panel._guide_pick(1)
        panel._render_guide()
        check("többválasztós: a Kész előtt még nem válasz", panel._current_question() is panel._qs[1]
              and panel._draft == panel._qs[1]["options"])
        panel._guide_pick(1)
        check("újra kattintva lekerül", panel._draft == ["Publikus API"])
        panel._guide_finish()
        check("a Kész rögzíti", panel._qs[1]["sel"] == ["Publikus API"])
        press(panel, Qt.Key_Backtab)
        check("a Shift+Tab kihagyja (mindegy)", panel._qs[2]["mindegy"]
              and panel._current_question() is panel._qs[3])
        panel._guide_typed("Csak a parser")
        check("a saját válasz is válasz", panel._qs[3]["own"] == "Csak a parser")
        fix_workers[:] = list(panel._workers)
        settle(app)
        check("a saját válasz is bekerül", "Csak a parser" in panel.edit.toPlainText())

        panel._scores = BEST
        panel._busy = False
        panel._render_scores(BEST)
        panel._render_guide()
        check("minden kész: küldésre hív", panel._current_step() == guide.READY)
        shot("6-kesz")
        check("kész állapotban a Tab nem küld", press(panel, Qt.Key_Tab) and not sent)
        check("a Ctrl+Enter küld", press(panel, Qt.Key_Return, Qt.ControlModifier) and sent and sent[-1][1])
        panel.on_delivered(True, "")
        check("küldés után tiszta lap", not panel.edit.toPlainText() and not panel._qs
              and panel.score_chip.number.text() == "–")

        panel.edit.setEnabled(True)
        panel.edit.setPlainText(TEXT)
        panel._guide_key = None
        panel._qs = [question()]
        panel._guide_pick(0)
        press(panel, Qt.Key_Escape)
        check("Esc átadja, és a még futó válasz is benne van", not sent[-1][1] and "Publikus API" in sent[-1][0])
        panel._answer_jobs.clear()
        panel.on_delivered(True, "")
        panel.show()

        menu = panel._build_more_menu()
        labels = [a.text() for a in menu.actions()]
        for key in ("rewrite", "save", "g_saved", "g_level", "settings"):
            check(f"a ⋯ menüben: {i18n.t(key)}", i18n.t(key) in labels)
        panel._show_tab(1)
        panel._render_guide()
        check("Mentett promptok: van út vissza, a lépés-sáv rejtve", panel.back_btn.isVisibleTo(panel)
              and not panel.guide.pill.isVisibleTo(panel))
        shot("7-mentett")
        panel._show_tab(0)

        for w in list(panel._workers):
            w.wait(2000)
        panel.close()


def test_switch(app, pb) -> None:
    print("Élő váltás a témák között")
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="classic", vault_log=False,
               mode="offline", complete_mode="off")
    panel = pb.InputPanel(lambda *_a: None, cfg)
    panel.cover(640, 90)
    panel.show()
    panel._do_relayout()
    old_h = panel.height()
    check("a régi témában a gombsor marad", not panel._guided and panel.bottom.isVisibleTo(panel))
    check("a régi témában a mód a gombsorban van", panel.mode_combo.parent() is panel.help_actions)
    panel.edit.setPlainText(TEXT)
    panel._scores = SCORES
    panel._qs = [question()]
    panel.edit.set_ghost(" és még")
    for theme_id in GUIDED:
        panel.apply_theme(theme_id)
        panel._do_relayout()
        panel.grab()
        check(f"{theme_id}: a mód a fejlécbe kerül", panel.mode_combo.parent() is panel.head)
        check(f"{theme_id}: a kártya alja a helyén", panel.card.geometry().bottom() ==
              panel.height() - pb.PANEL_PAD - 1, str(panel.card.geometry()))
        speech = theme.current()["guided"]["speech"]
        check(f"{theme_id}: a lépés a helyén van", (panel.guide.parent() is panel.speech) == speech)
        if speech:
            check("a szellem nem vágódik le", panel.perch.y() >= 0, str(panel.perch.y()))
    panel.apply_theme("classic")
    panel._do_relayout()
    check("vissza a gombsorra", not panel._guided and panel.bottom.isVisibleTo(panel)
          and panel.mode_combo.parent() is panel.help_actions and panel.guide.isHidden())
    check("a kérdések újra a régi soron", panel.q_toggle.isVisibleTo(panel))
    panel.edit.clear()
    panel._reset_suggestions()
    panel.edit.set_ghost("")
    for _ in range(10):                  # az elrejtett elemek méretét a Qt a következő körben adja
        app.processEvents()
    panel._do_relayout()
    check("a régi téma magassága nem változott", panel.height() == old_h, f"{panel.height()} vs {old_h}")
    panel.close()


def test_dark(app, pb, shots: Path | None) -> None:
    print("Sötét mód")
    for theme_id, dark in theme.DARK.items():
        check(f"{theme_id}: minden token megvan", set(dark) == set(theme.THEMES["classic"]),
              str(set(dark) ^ set(theme.THEMES["classic"])))
        if dark["guided"]:
            check(f"{theme_id}: az irányított tokenek is",
                  set(dark["guided"]) == set(theme.THEMES["clean_card"]["guided"]))
    cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="clean_card", vault_log=False,
               mode="offline", complete_mode="off")
    panel = pb.InputPanel(lambda *_a: None, cfg)
    panel.timer.start = lambda *_a: None
    panel.cover(640, 90)
    panel.show()
    check("alapból világos", not theme.is_dark() and theme.current() is theme.THEMES["clean_card"])
    seen: list[int] = []
    panel.theme_changed.connect(lambda: seen.append(1))

    dialog = pb.SettingsDialog(cfg, panel.apply_theme, panel.apply_dark)
    check("világosban a beállítások ablaka a rendszeré marad", dialog.styleSheet() == "")
    dialog.dark.setCurrentIndex(1)
    check("a kapcsoló azonnal vált", theme.is_dark() and theme.current() is theme.DARK["clean_card"])
    check("a panel, a gömb és a tálca is értesül", len(seen) == 1)
    check("a beállítások ablaka is sötét", theme.current()["popup_bg"] in dialog.styleSheet())
    check("mentés nélkül a beállítás nem változik", cfg["dark_mode"] is False)
    if shots:
        dialog.setFixedWidth(560)
        dialog.grab().save(str(shots / "dark-beallitasok.png"))
    panel.score_view._anim.setDuration(1)
    panel.edit.setPlainText(TEXT)
    panel.edit.moveCursor(QTextCursor.End)
    panel._scores = SCORES
    panel._render_scores(SCORES)

    for theme_id in GUIDED:
        panel.apply_theme(theme_id)
        check(f"{theme_id}: sötét változat él", theme.current() is theme.DARK[theme_id])
        for name, setup in (("ghost", lambda: panel.edit.set_ghost(" és gyorsítsd fel.")),
                            ("kerdes", lambda: (panel.edit.set_ghost(""), panel._qs.append(question()))),
                            ("kesz", lambda: panel._qs.clear())):
            setup()
            panel._scores = BEST if name == "kesz" else SCORES
            panel._render_scores(panel._scores)
            panel._busy = False
            panel._render_guide()
            panel.score_view._anim.stop()
            panel.score_view._step(1.0)
            for _ in range(5):
                app.processEvents()
            panel._do_relayout()
            if shots:
                panel.grab().save(str(shots / f"dark-{theme_id}-{name}.png"))
        panel.edit.set_ghost("")
        panel._scores = SCORES
    for theme_id in ("dawn_glass", "dawn_accent", "classic"):
        panel.apply_theme(theme_id)
        check(f"{theme_id}: az eleve sötét téma nem változik", theme.current() is theme.THEMES[theme_id])
    panel.apply_theme("butter_paper")
    check("a Vajpapírnak is van sötét változata", theme.current() is theme.DARK["butter_paper"])
    panel.grab()
    pb.Toast().apply_theme()
    menu = panel._build_more_menu()
    menu.deleteLater()
    panel.apply_theme("clean_card")
    panel.apply_dark(False)
    check("visszakapcsolva a világos a régi", theme.current() is theme.THEMES["clean_card"])
    panel._score_open = False
    panel.close()


def main() -> None:
    i18n.set_language("hu")
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    import app as pb
    test_next_step()
    test_flow(app, pb, shots)
    test_switch(app, pb)
    test_dark(app, pb, shots)
    print(f"\n{'Minden ellenőrzés sikeres.' if not FAILS else f'{len(FAILS)} hiba: {FAILS}'}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
