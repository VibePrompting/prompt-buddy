"""Loop engineer mode: loading, checklist, panel, rewrite limit; --api: real questions and rewrite.

Run:
    python tests/test_loop_mode.py          # offline (free): intercepted calls instead of the API
    python tests/test_loop_mode.py --api    # + real Claude calls on the examples in tests/loop_prompts.py
                                            #   (Haiku scoring + Sonnet rewrite, about 0.3-0.5 USD)

Runs with a temporary vault and settings file, the real ones are not touched.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_loop_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
config.save({**config.load(), "ui_lang": "hu"})   # these tests assume the Hungarian vault layout

import analyzer  # noqa: E402
import i18n  # noqa: E402
import modes  # noqa: E402

FAILS: list[str] = []
VAULT = TMP / "vault"
IDS = ["cel-kesz", "feladatlista", "egy-lepes", "allapot", "ellenorzes", "engedelyek",
       "megallas", "keret", "kontextus", "tiltasok"]


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_load() -> None:
    print("Loading and note")
    loaded = modes.load(str(VAULT))
    ids = [m.id for m in loaded]
    check("the mode at the end of the list, the existing order unchanged",
          ids == ["altalanos", "kodolas", "iskola", "uzleti", "elemzes", "dokumentacio",
                  "marketing", "loop"], str(ids))
    loop = loaded[-1]
    check("id, icon, title", (loop.id, loop.icon, loop.title) == ("loop", "🔁", "Loop engineer"))
    note = VAULT / "50 Prompt Buddy" / "Módok" / "Loop engineer.md"
    check("the note was created in the vault by itself", note.exists())
    missing = [i for i in IDS if f"- {i} |" not in loop.text]
    check("all 10 checklist ids in the note", not missing, ", ".join(missing))
    names = [n for n, _s in loop.methods]
    check("the methods are read (the checklist does not mix in)",
          len(names) == 6 and "Haladásnapló" in names and not any(n in IDS for n in names), str(names))
    note.write_text(note.read_text(encoding="utf-8") + "\n- saját sor\n", encoding="utf-8")
    modes.ensure(str(VAULT))
    check("an edited note is not overwritten", "saját sor" in note.read_text(encoding="utf-8"))
    i18n.set_language("en")
    check("English name in the English UI", i18n.mode_title("loop", loop.title) == "Loop engineer")
    i18n.set_language("hu")


def test_rewrite_limit() -> None:
    print("Rewrite: length limit and truncation flag (intercepted API call)")
    calls = []

    def fake(model, system, user, max_tokens, schema=None, effort=None, timeout=None, kind=""):
        calls.append({"max_tokens": max_tokens, "timeout": timeout})
        return ("átírt prompt", fake.stop)

    orig_full, orig_score = analyzer._ask_full, analyzer.score
    analyzer._ask_full = fake
    analyzer.score = lambda *a, **k: {"score": 70, "scores": {}}
    try:
        cfg = {"mode": "api", "rewrite_model": "claude-sonnet-5-5", "analyze_model": "x"}
        fake.stop = "max_tokens"
        res = analyzer.rewrite_and_score("Írj egy hosszú loop promptot nekem most", {}, [], cfg)
        check("truncated answer: truncated = True", res["truncated"] is True)
        check(f"the limit is {analyzer.REWRITE_MAX_TOKENS} tokens, with its own timeout",
              calls[-1] == {"max_tokens": analyzer.REWRITE_MAX_TOKENS,
                            "timeout": analyzer.REWRITE_TIMEOUT_S}, str(calls[-1]))
        fake.stop = "end_turn"
        res = analyzer.rewrite_and_score("Írj egy hosszú loop promptot nekem most", {}, [], cfg)
        check("full answer: truncated = False", res["truncated"] is False)
        check("the old rewrite() still returns text unchanged",
              analyzer.rewrite("Írj egy hosszú loop promptot", {}, cfg) == "átírt prompt")
        off = analyzer.rewrite_and_score("Írj egy rövid levelet a csapatnak", {"Kinek?": "csapat"},
                                         [], {"mode": "offline"})
        check("offline mode: no truncation", off["truncated"] is False)
    finally:
        analyzer._ask_full, analyzer.score = orig_full, orig_score


def test_panel() -> None:
    print("Panel (offscreen): the mode text reaches all four steps")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    seen: dict[str, str] = {}

    def wait(cond, secs=5.0):
        end = time.time() + secs
        while not cond() and time.time() < end:
            qapp.processEvents()
            time.sleep(0.01)

    orig = (analyzer.score, analyzer.questions, analyzer.autofix, analyzer.rewrite_and_score)
    analyzer.score = lambda text, cfg, mode="", *a, **k: (
        seen.__setitem__("score", mode) or {"score": 40, "scores": {d: 40 for d in analyzer.DIMS}})
    analyzer.questions = lambda text, bank, cfg, answered=None, context="", mode="", *a, **k: (
        seen.__setitem__("questions", mode) or {"questions": [], "filled": [], "covered": []})
    analyzer.autofix = lambda text, level, cfg, context="", mode="", *a, **k: (
        seen.__setitem__("autofix", mode) or [])
    analyzer.rewrite_and_score = lambda text, answers, bank, cfg, context="", mode="", *a, **k: (
        seen.__setitem__("rewrite", mode) or {"text": "átírt", "after": None, "truncated": True})
    try:
        cfg = config.load()
        cfg.update({"vault_path": str(VAULT), "mode": "api", "complete_mode": "off",
                    "fix_level": 2, "prompt_mode": "altalanos"})
        p = app.InputPanel(lambda *_a: None, cfg)
        idx = p.mode_combo.findData("loop")
        check("the mode in the list, with an icon", idx >= 0 and "🔁" in p.mode_combo.itemText(idx),
              p.mode_combo.itemText(idx) if idx >= 0 else "nincs")
        p.mode_combo.setCurrentIndex(idx)
        check("selected: prompt_mode = loop", cfg["prompt_mode"] == "loop")
        p.edit.setPlainText("Refaktoráld a Prompt Buddyt, és írj hozzá teszteket, amíg kész nem lesz.")
        p.timer.stop()
        p._start_analysis()
        wait(lambda: {"score", "questions", "autofix"} <= seen.keys())
        p._start_rewrite()
        wait(lambda: "rewrite" in seen)
        for step in ("score", "questions", "autofix", "rewrite"):
            check(f"{step}: gets the Loop engineer text", "Szempontlista" in seen.get(step, ""))
        wait(lambda: "⚠" in p.status.text())
        check("a warning in the status line for a truncated rewrite", "hosszkorlát" in p.status.text(),
              p.status.text())
        p.close()
        qapp.processEvents()
    finally:
        analyzer.score, analyzer.questions, analyzer.autofix, analyzer.rewrite_and_score = orig


def test_api() -> None:
    print("Real API: questions and rewrite on the examples (tests/loop_prompts.py)")
    from loop_prompts import LOOP_PROMPTS, SECTIONS
    import vault
    cfg = config.load()
    cfg["mode"] = "api"
    mode = next(m for m in modes.load(str(VAULT)) if m.id == "loop").text
    bank = vault.load_bank(str(VAULT))
    full = facts = better = 0
    for n, ex in enumerate(LOOP_PROMPTS, 1):
        text = ex["text"]
        try:
            before = analyzer.score(text, cfg, mode)
            qs = analyzer.questions(text, bank, cfg, [], "", mode)
            res = analyzer.rewrite_and_score(text, {}, bank, cfg, "", mode)
        except analyzer.AnalysisError as exc:
            check(f"#{n} API call", False, str(exc))
            continue
        out, low = res["text"], res["text"].lower()
        miss = [name for name, keys in SECTIONS if not any(k in low for k in keys)]
        lost = [k for k in ex["keep"] if not any(alt in out for alt in k.split("|"))]
        # must not grant permission on the user's behalf: push / install only as a ban or a placeholder
        risky = [ln.strip() for ln in out.splitlines()
                 if re.search(r"(szabad|allowed|may|engedélyezett)", ln, re.I)
                 and re.search(r"\b(push|pusholni|install|telepít)", ln, re.I)
                 and not re.search(r"(nem|tilos|not|never|\[|csak ha|only if)", ln, re.I)]
        check(f"#{n}: does not grant push or install on the user's behalf", not risky, str(risky[:1]))
        goal_ok = (not ex["goal"]) or "/goal" in out
        gain = res["after"] and res["after"]["score"] > before["score"]
        full += not miss and goal_ok
        facts += not lost
        better += bool(gain)
        print(f"  #{n}: {len(out)} characters, score {before['score']} → "
              f"{res['after']['score'] if res['after'] else '—'}, truncated: {res['truncated']}, "
              f"questions: {[q['question'] for q in qs['questions']]}")
        if miss or not goal_ok:
            print(f"      missing section: {miss}{'' if goal_ok else ' + /goal block'}")
        if lost:
            print(f"      lost fact: {lost}")
        check(f"#{n}: at least one question about the missing sections", bool(qs["questions"]))
        check(f"#{n}: not truncated", not res["truncated"])
    total = len(LOOP_PROMPTS)
    check(f"every required section in ≥ 80% ({full}/{total})", full >= 0.8 * total)
    check(f"the user's facts kept everywhere ({facts}/{total})", facts == total)
    check(f"the score is higher afterwards in ≥ 80% ({better}/{total})", better >= 0.8 * total)


def main() -> int:
    test_load()
    test_rewrite_limit()
    test_panel()
    if "--api" in sys.argv:
        test_api()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
