"""Live check on macOS in a Chrome window of its own: the real tracker, controller and keys.

Opens a local page that looks like claude.ai to the tracker. It takes the keyboard for about a minute; nothing is
sent anywhere (the AI calls are replaced). The terminal needs the Accessibility and Screen Recording permissions.
Runs on GitHub's macOS machines too (.github/workflows/macos.yml).

Run:
    python tests/live_mac.py [folder for screenshots]
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_live_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import analyzer  # noqa: E402
import app as pb  # noqa: E402
import fieldreader as fr  # noqa: E402
import journal  # noqa: E402
import mac_tracker as mt  # noqa: E402
import mac_util as mu  # noqa: E402

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PAGE = """<!DOCTYPE html><meta charset=utf-8><title>Claude PBTEST</title>
<style>body{font:15px -apple-system;background:#262624;color:#eee} p{margin:0;line-height:21px}
.rounded-composer{position:relative;border:1px solid #555;border-radius:12px;background:#303030;padding:12px 44px 44px;margin-top:260px}
.ProseMirror{outline:none;min-height:21px;position:relative} #ph{position:absolute;color:#999;line-height:21px} .off{display:none}</style>
<div id=sent></div><div class="rounded-composer" role="group"><div id=ph aria-hidden=true>How can I help you?</div>
<div contenteditable role="textbox" aria-multiline="true" class="tiptap ProseMirror" id=f><p><br></p></div></div>
<script>f.oninput=()=>ph.classList.toggle('off',!!f.innerText.trim());
f.onkeydown=e=>{if(e.key=='Enter'&&!e.shiftKey){e.preventDefault();
document.title='Claude SENT '+f.innerText.replace(/\\s+/g,' ').trim();f.innerHTML='<p><br></p>';f.oninput()}};
f.focus()</script>"""
FAILS: list[str] = []
ALLOWED: set[int] = set()


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""), flush=True)
    if not ok:
        FAILS.append(name)


def wait(cond, ms: int = 8000) -> bool:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QTest.qWait(50)
        if cond():
            return True
    return False


def guard() -> None:
    """Keys go only to the test page or to our own windows."""
    if mu.front_pid() not in ALLOWED:
        raise SystemExit(f"Stopped: another app is in front ({mt._name(mu.front_pid())!r}).")


def press(*vks: int) -> None:
    guard()
    mu.key_combo(*vks)
    QTest.qWait(40)


def type_text(text: str, gap: int = 40) -> None:
    for ch in text:
        guard()
        mu.type_char(ch)
        QTest.qWait(gap)


def main() -> int:
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    qapp = QApplication([])
    mu.prepare(qapp)
    check("Accessibility is allowed", mu.trusted())
    print("  Screen Recording allowed:", mu.can_see_screen())
    (TMP / "vault").mkdir()
    (TMP / "p.html").write_text(PAGE, encoding="utf-8")
    journal._append = lambda obj: None
    journal.finish = lambda *a: None
    analyzer.score = lambda *a, **k: {"score": 55, "scores": {}}
    proc = subprocess.Popen([CHROME, f"--user-data-dir={TMP / 'chrome'}", "--no-first-run",
                             "--no-default-browser-check", f"--app={(TMP / 'p.html').as_uri()}",
                             "--window-size=900,640", "--window-position=80,80"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ALLOWED.update({proc.pid, os.getpid()})
    tr = None

    def shot(name: str) -> None:
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            subprocess.run(["screencapture", "-x", str(shots / f"{name}.png")])
    try:
        if not wait(lambda: mu.front_window(proc.pid), 30000):
            check("the test window opened", False)
            return 1
        QTest.qWait(3000)
        mu.activate_pid(proc.pid)
        cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="clean_card", vault_log=False,
                   complete_mode="off", next_suggest=False)
        tr = mt.ClaudeTracker(os.getpid(), debug=True)
        c = pb.Controller(tr, cfg)
        p = c.panel
        tr.start()

        def title() -> str:
            w = mt.attr(mt.AXUIElementCreateApplication(proc.pid), "AXMainWindow")
            return str(mt.attr(w, "AXTitle") or "") if w is not None else ""

        print("The ghost and the panel")
        check("the input box is found", wait(lambda: c.state.visible, 20000), str(c.state))
        check("the ghost is there", wait(lambda: c.bubble.isVisible()))
        shot("1-ghost")
        if not c.state.visible:
            return 1
        i, b = c.state.input, c.bubble.ghost_global_rect()
        check("… on the box's top edge", abs(b.bottom() - i[1]) < 6 and i[0] <= b.left() <= i[2], f"{b} {i}")
        c.toggle_panel()
        check("the panel takes the keyboard", wait(lambda: p.isVisible() and p.edit.hasFocus()))
        tr.delivered.connect(lambda ok, msg: print("  delivered:", ok, msg, flush=True))
        QTest.qWait(500)
        print("  in front:", mt._name(mu.front_pid()), "active:", mu.NSApp.isActive(), flush=True)
        type_text("Hello from the panel")
        check("typing goes into it", wait(lambda: p.edit.toPlainText() == "Hello from the panel"), repr(p.edit.toPlainText()))
        shot("2-panel")
        press(mu.VK_CONTROL, mu.VK_RETURN)
        check("Cmd+Enter sends it through the app", wait(lambda: "SENT Hello from the panel" in title()), title())

        check("the panel is empty and closed", wait(lambda: not p.edit.toPlainText() and not p.isVisible()))

        print("Ghost only")
        p.apply_theme("ghost_only")
        mu.activate_pid(proc.pid)
        QTest.qWait(800)
        print("  in front:", mt._name(mu.front_pid()), "active:", mu.NSApp.isActive(), flush=True)
        type_text("one shrot line")
        check("the app's field is read", wait(lambda: p.edit.toPlainText() == "one shrot line"),
              repr(p.edit.toPlainText()))
        got: list = []
        tr.replaced.connect(lambda ok, msg, after: got.append((ok, msg, after)))
        tr.replace(fr.Replace("one shrot line", "replace", "short", "shrot"))
        wait(lambda: bool(got))
        check("a fix changes only its part", bool(got) and got[-1][0] and got[-1][2] == "one short line", str(got))
        tr.replace(fr.Replace("one short line", "append", " more"))
        wait(lambda: len(got) > 1)
        check("append", len(got) > 1 and got[-1][2] == "one short line more", str(got[-1:]))
        c.toggle_panel()
        check("the ghost's menu opens", wait(lambda: c._menu is not None and c._menu.isVisible()))
        QTest.qWait(400)
        shot("3-menu")
        c._menu.close()
        p.show_view("saved")
        check("a card opens with the keyboard", wait(lambda: p.isVisible() and p.search.hasFocus()
                                                     and mu.front_pid() == os.getpid()))
        press(0x35)
        check("Esc closes it", wait(lambda: not p.isVisible()))
        check("after it the app is in front again", wait(lambda: mu.front_pid() == proc.pid))
        press(mu.VK_CONTROL, mu.VK_A)
        press(0x33)
        wait(lambda: not p.edit.toPlainText())

        print("Chameleon")
        p.apply_theme("chameleon")
        cover = p.cover_win
        if not mu.can_see_screen():
            print("  skipped: no Screen Recording permission")
        else:
            check("the cover is there", wait(lambda: cover.isVisible(), 15000),
                  f"{c._field} {c.state} {cover.look} aside={p.aside()}")
            check("the box's colour", cover.look is not None and all(abs(v - 48) < 8 for v in cover.look.fill),
                  str(cover.look))
            check("it has the keyboard without a click", wait(lambda: p.edit.hasFocus()))
            shot("4-cover-empty")
            type_text("Hello cover")
            check("typing goes into the cover", wait(lambda: p.edit.toPlainText() == "Hello cover"), repr(p.edit.toPlainText()))
            shot("5-cover")
            press(mu.VK_RETURN)
            check("Enter sends it", wait(lambda: "SENT Hello cover" in title()), title())
    finally:
        if tr is not None:
            tr.stop()
        proc.terminate()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}", flush=True)
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    sys.exit(main())
