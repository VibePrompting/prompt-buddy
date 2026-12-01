"""Vault notes in the model calls: the excerpt block in questions, fixes, rewrite and next-prompt
suggestions; the selection stays for the prompt; the 📎 mark.

Run:
    python tests/test_vault_reader_ui.py

No API calls: the analyzer calls are replaced by fakes that record the context they get and fail
(non-fatal). A synthetic vault in a temporary folder; offscreen Qt. Exit code: 0 = all checks
passed, 1 = at least one failed.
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

TMP = Path(tempfile.mkdtemp(prefix="pb_vault_reader_ui_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
VAULT = TMP / "vault"

from PySide6.QtWidgets import QApplication  # noqa: E402

import analyzer  # noqa: E402
import i18n  # noqa: E402
import journal  # noqa: E402
import nextprompt  # noqa: E402
import vault_reader  # noqa: E402

journal.LOG_DIR = TMP / "log"
FAILS: list[str] = []
SEEN: dict[str, list[str]] = {"questions": [], "autofix": [], "rewrite": []}
BLOCK = vault_reader.HEADER.strip()
PROMPT = "a számlák iktatását automatizálnám, hogyan kezdjem"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def wait(app, ms: int, until=None) -> None:
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        if until is not None and until():
            return
        time.sleep(0.01)


def fake(kind):
    def f(*args, **_kw):
        ctx = next((a for a in args if isinstance(a, str) and ("###" in a or a == "")), None)
        # the context argument: the one that holds the context cards (they start with "###")
        SEEN[kind].append(ctx if ctx is not None else "")
        raise analyzer.AnalysisError("fake", fatal=False)
    return f


analyzer.questions = fake("questions")
analyzer.autofix = fake("autofix")
analyzer.rewrite_and_score = fake("rewrite")


def _no_score(*_a, **_kw):
    # the typing-pause score round: no network in the tests (a thread still trying to reach the
    # provider at exit crashed the process with exit code 127)
    raise analyzer.AnalysisError("fake", fatal=False)


analyzer.score = _no_score


def build_vault() -> None:
    p = VAULT / "40 Pénzügyek" / "41 Iktatás" / "Számla iktatás.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# Számla iktatás\n\n## Döntésnapló\n- A számlák iktatása kézzel történik.\n",
                 encoding="utf-8")
    (VAULT / "70 Privát").mkdir(parents=True, exist_ok=True)
    (VAULT / "70 Privát" / "Titok.md").write_text("# Titok\n\nszámlák iktatás\n", encoding="utf-8")


def new_cfg(**kw) -> dict:
    return {**config.DEFAULTS, "vault_path": str(VAULT), "vault_log": False, "mode": "api",
            "complete_mode": "off", "pause_ms": 50, "min_chars": 10, "panel_theme": "classic", **kw}


def new_panel(pb, **kw):
    panel = pb.InputPanel(lambda *_a: None, new_cfg(**kw))
    panel.cover(640, 90)
    panel.show()
    panel.set_target("Claude desktop")
    return panel


def deep(app, panel, text: str) -> None:
    for v in SEEN.values():
        v.clear()
    panel._start_deep(text)
    wait(app, 2000, until=lambda: SEEN["questions"])


def test_calls(app, pb) -> None:
    print("The block in the calls")
    panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"])
    panel.edit.setPlainText(PROMPT)
    deep(app, panel, PROMPT)
    q = SEEN["questions"][0] if SEEN["questions"] else ""
    check("questions get the note's excerpt", BLOCK in q and "Számla iktatás" in q, q[-200:])
    check("the private folder is never read", "Titok" not in q)
    if SEEN["autofix"]:
        check("fixes get it too", BLOCK in SEEN["autofix"][0])
    check("the context cards come first", q.find(BLOCK) > 0 and not q.startswith(BLOCK))
    check("the 📎 mark shows the note", panel.notes_mark.isVisibleTo(panel)
          and panel.notes_mark.text() == "📎 " + i18n.t("notes_n", n=1)
          and "Számla iktatás" in panel.notes_mark.toolTip(), panel.notes_mark.text())
    first = q[q.find(BLOCK):]
    deep(app, panel, PROMPT + " lépésről lépésre")
    q2 = SEEN["questions"][0] if SEEN["questions"] else ""
    check("a small edit keeps the block byte-identical", q2[q2.find(BLOCK):] == first)

    panel._start_rewrite()
    wait(app, 2000, until=lambda: SEEN["rewrite"])
    check("the rewrite gets it", bool(SEEN["rewrite"]) and BLOCK in SEEN["rewrite"][0])

    panel.set_project("Other project")
    check("a project change resets the selection", panel._picker.current == [])


def test_mark_layout(app, pb) -> None:
    """The 📎 row takes room of its own: the panel grows with it, the feedback bar is not squeezed."""
    print("The mark's room")
    from types import SimpleNamespace
    for theme_name in ("classic", "talking_ghost"):
        panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"], panel_theme=theme_name)
        panel.set_pending({"final_text": "A previous prompt"})
        wait(app, 200)
        h0 = panel.height()
        panel._show_notes([SimpleNamespace(title="Számla iktatás")])
        wait(app, 200)
        grown = panel.height() - h0
        check(f"{theme_name}: the panel grows by the mark's row", grown >= panel.notes_mark.sizeHint().height(),
              f"grew {grown} px")
        bar = panel.fb_bar
        btn = panel.fb_skip
        bottom = btn.mapTo(bar, btn.rect().bottomLeft()).y()
        check(f"{theme_name}: the feedback buttons are not cut off", bottom < bar.height(),
              f"button bottom {bottom}, bar {bar.height()}")
        panel._show_notes([])
        wait(app, 200)
        check(f"{theme_name}: the panel shrinks back without the mark", panel.height() == h0,
              f"{panel.height()} vs {h0}")


VAGUE = "szeretnék egy jobb munkafolyamatot a beérkező papírokhoz"   # no word of any title


def test_ai_pick(app, pb) -> None:
    """Phase C: with "AI when unsure", an unsure prompt gets one background pick; the round goes out
    at once with the local result and the next round uses the AI's choice."""
    print("The AI pick (Phase C)")
    calls: list[tuple] = []
    reply: list = [None]

    def fake_pick(cfg, text, cands):
        calls.append((text, [n.title for n in cands]))
        time.sleep(0.05)
        if reply[0] == "error":
            # a fresh exception each time: a stored one would keep the worker thread's frames (and
            # the Worker) alive past the QApplication through its traceback, crashing the exit
            raise analyzer.AnalysisError("down", fatal=False)
        return [n for n in cands if n.title in (reply[0] or ())]

    orig = vault_reader.ai_pick
    vault_reader.ai_pick = fake_pick
    try:
        reply[0] = ("Számla iktatás",)
        panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"], vault_finder="ai")
        panel.edit.setPlainText(VAGUE)
        deep(app, panel, VAGUE)
        q = SEEN["questions"][0] if SEEN["questions"] else ""
        check("the first round goes out at once, with the local result (nothing)", BLOCK not in q)
        wait(app, 2000, until=lambda: panel._picker.ai is not None)
        check("an unsure prompt: one pick call", len(calls) == 1, str(calls))
        check("the candidates are from the allowed folders only",
              bool(calls) and "Titok" not in calls[0][1], str(calls[:1]))
        deep(app, panel, VAGUE + " lépésenként")
        q = SEEN["questions"][0] if SEEN["questions"] else ""
        check("the next round gets the AI's note", BLOCK in q and "Számla iktatás" in q, q[-150:])
        check("the 📎 mark shows it", "Számla iktatás" in panel.notes_mark.toolTip())
        deep(app, panel, VAGUE + " lépésenként, röviden")
        wait(app, 200)
        check("once per prompt session", len(calls) == 1, str(len(calls)))

        calls.clear()
        panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"])          # default: local only
        deep(app, panel, VAGUE)
        wait(app, 200)
        check("local only (default): no pick call", calls == [])

        panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"], vault_finder="ai")
        deep(app, panel, PROMPT)
        wait(app, 200)
        check("a clear local winner: no pick call", calls == [], str(calls))

        panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"], vault_finder="ai")
        deep(app, panel, VAGUE)
        panel._reset_notes()                               # sent / cleared / another project meanwhile
        wait(app, 500)
        check("a late result after a reset is dropped", panel._picker.ai is None)
        deep(app, panel, VAGUE)
        wait(app, 500)
        check("the next prompt asks again (its own session)", len(calls) == 2, str(len(calls)))

        calls.clear()
        reply[0] = "error"
        panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"], vault_finder="ai")
        deep(app, panel, VAGUE)
        wait(app, 500)
        deep(app, panel, VAGUE + " most")
        wait(app, 300)                 # deep() returns while its worker threads are still finishing
        check("a failed pick: quiet, the local result stays, no new call",
              len(calls) == 1 and panel._picker.ai is None and "down" not in panel.status.text(),
              f"{len(calls)} {panel.status.text()!r}")
    finally:
        vault_reader.ai_pick = orig


def test_off(app, pb) -> None:
    print("Off")
    panel = new_panel(pb)                          # no folders allowed (the default)
    panel.edit.setPlainText(PROMPT)
    deep(app, panel, PROMPT)
    q = SEEN["questions"][0] if SEEN["questions"] else ""
    check("no folders allowed: no block", bool(SEEN["questions"]) and BLOCK not in q)
    check("no folders allowed: no mark", not panel.notes_mark.isVisibleTo(panel))
    panel = new_panel(pb, vault_read_folders=["40 Pénzügyek"], mode="offline")
    check("offline: no block", panel._vault_block(PROMPT) == "")


def test_suggestions(app, pb) -> None:
    print("Next-prompt suggestions")
    import tracker
    runs: list[str] = []

    def fake_run(tail, cfg, watcher, mode="", context="", examples=None):
        runs.append(context)
        return []

    orig = nextprompt.run
    nextprompt.run = fake_run
    try:
        ctrl = pb.Controller(tracker.ClaudeTracker(os.getpid()), new_cfg(vault_read_folders=["40 Pénzügyek"]))
        clock = [100.0]
        ctrl._now = lambda: clock[0]
        tail = "Itt a terv a számlák iktatásához. Mehet?"
        for at in (100.0, 100.0 + nextprompt.STABLE_S + 0.1):
            clock[0] = at
            ctrl._on_conversation("Claude desktop:1", tail, False)
        wait(app, 2000, until=lambda: runs)
        check("the suggestion call gets the block", bool(runs) and BLOCK in runs[0],
              runs[0][-150:] if runs else "no call")
    finally:
        nextprompt.run = orig


def main() -> int:
    app = QApplication.instance() or QApplication([])
    i18n.set_language("en")
    build_vault()
    import app as pb
    if "--suggestions" in sys.argv:
        test_suggestions(app, pb)
    else:
        test_calls(app, pb)
        test_mark_layout(app, pb)
        test_ai_pick(app, pb)
        test_off(app, pb)
        # the Controller (with its own panel) in a process of its own: next to the panels above it
        # made the process exit with code 127 after all checks passed (main does the same; test only)
        import subprocess
        res = subprocess.run([sys.executable, __file__, "--suggestions"], capture_output=True,
                             text=True, encoding="utf-8", timeout=180)
        print(res.stdout.rstrip())
        check("the suggestion part ran cleanly", res.returncode == 0, f"exit {res.returncode}")
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
