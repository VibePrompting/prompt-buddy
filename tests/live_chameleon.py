"""Live check of the "Chameleon" appearance in an Edge window of its own, with real keys.

Opens a local page that looks like claude.ai to the tracker, and runs the real tracker and controller on it.
For about 25 seconds it takes the keyboard focus: do not type meanwhile. Nothing is sent anywhere (the AI calls
are replaced), and no other window is touched.

Run:
    python tests/live_chameleon.py [folder for screenshots]
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_live_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import uiautomation as auto  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import analyzer  # noqa: E402
import app as pb  # noqa: E402
import fieldreader as fr  # noqa: E402
import journal  # noqa: E402
import tracker  # noqa: E402
import winutil  # noqa: E402

EDGE = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
NAME = "PBTEST chameleon"       # not "Claude": a Prompt Buddy running beside the test must not join in
tracker.TARGETS = tuple(replace(t, title_contains=NAME) if t.name == "claude.ai" else t for t in tracker.TARGETS)
PAGE = f"""<!DOCTYPE html><meta charset=utf-8><title>{NAME}</title>
<style>body{{font:15px 'Segoe UI';background:#262624;color:#eee}} p{{margin:0;line-height:21px}}
.rounded-composer{{border:1px solid #555;border-radius:12px;background:#303030;padding:12px 44px 44px;margin-top:200px}}
.rounded-composer{{position:relative}} .ProseMirror{{outline:none;min-height:21px;position:relative}}
#ph{{position:absolute;color:#999;line-height:21px}} .off{{display:none}}</style>
<div id=sent></div><div class="rounded-composer" role="group">
<div id=ph aria-hidden=true>How can I help you?</div>
<div contenteditable role="textbox" class="tiptap ProseMirror" id=f><p><br></p></div>
<button id=b aria-haspopup=menu aria-expanded=false style="position:absolute;right:60px;bottom:8px">Model</button>
<button style="position:absolute;left:8px;top:10px">+</button></div>
<div id=m role=menu hidden style="position:fixed;background:#111;border:1px solid #777;padding:8px;width:200px">
<div role=menuitem tabindex=-1 id=i1>Fast</div><div role=menuitem tabindex=-1>Deep</div><div role=menuitem>Max</div></div>
<script>f.oninput=()=>ph.classList.toggle('off',!!f.innerText.trim());
f.onkeydown=e=>{{if(e.key=='Enter'&&!e.shiftKey){{e.preventDefault();
let d=document.createElement('div');d.textContent='SENT '+f.innerText;sent.append(d);f.innerHTML='<p><br></p>';f.oninput()}}}};
b.onclick=()=>{{let o=m.hidden;m.hidden=!o;b.setAttribute('aria-expanded',o);let r=b.getBoundingClientRect();
m.style.left=r.left-60+'px';m.style.bottom=innerHeight-r.top+4+'px';if(o)i1.focus()}};
f.focus()</script>"""
FAILS: list[str] = []
ALLOWED: set[int] = set()       # the test window


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""), flush=True)
    if not ok:
        FAILS.append(name)


def wait(cond, ms: int = 6000) -> bool:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QTest.qWait(50)
        if cond():
            return True
    return False


def guard() -> None:
    """Keys go only to the test page or to our own windows, never to a window the user works in."""
    fg = tracker.user32.GetForegroundWindow()
    if fg not in ALLOWED and tracker._pid_of(fg or 0) != os.getpid():
        raise SystemExit(f"Stopped: another window is in front ({tracker._proc_name(tracker._pid_of(fg or 0))}, "
                         f"{tracker._title_of(fg or 0)!r}).")


def press(*vks: int) -> None:
    guard()
    winutil.key_combo(*vks)


def type_text(text: str, gap: int = 15) -> None:
    for ch in text:
        guard()
        winutil.type_char(ch)
        QTest.qWait(gap)


def main() -> int:
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    qapp = QApplication([])
    (TMP / "vault").mkdir()
    (TMP / "p.html").write_text(PAGE, encoding="utf-8")
    journal._append = lambda obj: None
    journal.finish = lambda *a: None
    analyzer.score = lambda *a, **k: {"score": 55, "scores": {}}
    proc = subprocess.Popen([str(EDGE), f"--user-data-dir={TMP / 'edge'}", "--no-first-run", "--no-default-browser-check",
                             "--disable-features=msEdgeWelcomePage,msImplicitSignin,msForceBrowserSignIn",
                             "--force-renderer-accessibility", f"--app={(TMP / 'p.html').as_uri()}",
                             "--window-size=800,560"])
    tr = None
    try:
        win = auto.WindowControl(searchDepth=1, SubName=NAME)
        if not win.Exists(15):
            print("The test window did not open.")
            return 1
        QTest.qWait(2000)
        hwnd = win.NativeWindowHandle
        ALLOWED.add(hwnd)
        target = tracker.target_for(hwnd)
        inp, _n = tracker.ClaudeTracker._find_input(win, target)
        box = tracker.ClaudeTracker._composer_box_ctrl(inp, target)
        cfg = dict(config.DEFAULTS, vault_path=str(TMP / "vault"), panel_theme="chameleon", vault_log=False,
                   complete_mode="off", next_suggest=False)
        tr = tracker.ClaudeTracker(os.getpid())
        c = pb.Controller(tr, cfg)
        p, cover = c.panel, c.panel.cover_win
        tr.start()
        win.SetActive()
        inp.SetFocus()

        def text() -> str:
            return fr.read(inp, target.name) or ""

        def sent() -> list[str]:
            return [x.Name for x, _d in auto.WalkControl(win, maxDepth=30) if (x.Name or "").startswith("SENT ")]

        def shot(name: str) -> None:
            if shots:
                b = box.BoundingRectangle
                x, y, w, h = b.left - 20, b.top - 170, b.right - b.left + 40, b.bottom - b.top + 190
                QImage(winutil.grab_screen(x, y, w, h), w, h, QImage.Format_RGB32).save(str(shots / f"{name}.png"))

        if not wait(lambda: cover.isVisible()):
            check("the cover is there", False, f"{c.state} {c._field} {cover.look} in front: "
                  f"{tracker._proc_name(tracker._pid_of(tracker.user32.GetForegroundWindow() or 0))}")
            return 1
        check("the cover is there", True)
        check("it has the keyboard without a click", wait(lambda: p.edit.hasFocus()))
        check("the box's colour", wait(lambda: cover.look is not None and cover.look.fill == (48, 48, 48)), str(cover.look))
        QTest.qWait(300)
        shot("1-empty")
        type_text("Hello from the cover")
        QTest.qWait(300)
        check("typing goes into the cover", p.edit.toPlainText() == "Hello from the cover" and not text(),
              f"{p.edit.toPlainText()!r} {text()!r}")
        shot("2-typed")
        press(0x10, 0x0D)
        type_text("second line")
        press(0x10, 0x0D)
        type_text("third line")
        QTest.qWait(300)
        shot("3-grown")
        press(0x0D)
        check("Enter sends it through the app", wait(lambda: bool(sent()))
              and "Hello from the cover" in sent()[0] and "third line" in sent()[0], str(sent()))
        shot("3b-sent")
        check("afterwards the keyboard is in the cover again", wait(lambda: p.edit.hasFocus()) and not p.aside())
        type_text("next")
        QTest.qWait(200)
        check("… and typing goes on there", p.edit.toPlainText() == "next", repr(p.edit.toPlainText()))
        for _ in range(4):
            press(0x08)
        type_text("/ab", gap=90)                    # a person's speed: the focus changes hands after the "/"
        check("/ and what follows goes to the app's field", wait(lambda: text() == "/ab"), repr(text()))
        check("… and the cover steps aside", wait(lambda: p.aside() and not cover.isVisible()))
        shot("4-aside")
        for _ in range(3):
            press(0x08)
        check("the field is empty: the cover is back with the keyboard",
              wait(lambda: not p.aside() and p.edit.hasFocus(), 9000),
              f"aside={p.aside()} field={c._field} gone={p._gone is not None} fails={c._grab_fails}")
        c.toggle_panel()
        QTest.qWait(300)
        check("the ghost's menu opens", c._menu.isVisible())
        shot("5-menu")
        press(0x1B)
        check("after it the keyboard is in the cover", wait(lambda: not c._menu.isVisible() and p.edit.hasFocus()))

        print("The app's own menu")
        type_text("one")
        press(0x10, 0x0D)
        type_text("two")
        QTest.qWait(300)
        model = next(x for x, _d in auto.WalkControl(win, maxDepth=30) if x.Name == "Model")
        guard()
        tracker.user32.SetForegroundWindow(hwnd)        # as a click on the button would do
        model.GetExpandCollapsePattern().Expand(waitTime=0)
        check("it opens: our text box and the ghost make way",
              wait(lambda: not cover.isVisible() and not c.bubble.isVisible()))
        menu = next((x for x, _d in auto.WalkControl(win, maxDepth=30) if x.ControlTypeName == "MenuControl"), None)
        r = menu.BoundingRectangle if menu else None
        hit = r and tracker.user32.GetAncestor(tracker.user32.WindowFromPoint(
            tracker.wintypes.POINT((r.left + r.right) // 2, (r.top + r.bottom) // 2)), tracker.GA_ROOT)
        check("a click on it reaches the app", hit == hwnd, f"{r} {hit}")
        shot("6-app-menu")
        model.GetExpandCollapsePattern().Collapse(waitTime=0)
        check("it closes: the text is back", wait(lambda: cover.isVisible() and c.bubble.isVisible())
              and p.edit.toPlainText() == "one\ntwo", repr(p.edit.toPlainText()))
        shot("7-after-menu")

        print("Window sizes")
        win.MoveWindow(40, 0, 520, 420)
        check("520x420: the box is cut off, nothing of ours hangs outside", wait(lambda: not cover.isVisible()))
        for w, h, x, y in ((520, 700, 40, 0), (1500, 900, 60, 40), (800, 560, 200, 120)):
            win.MoveWindow(x, y, w, h)
            QTest.qWait(1500)
            b, t = box.BoundingRectangle, inp.BoundingRectangle
            g = tracker.window_rect(int(cover.winId()))
            check(f"{w}x{h}: in place", cover.isVisible() and abs(g[0] - b.left) <= 3 and abs(g[2] - b.right) <= 3
                  and t.bottom - 3 <= g[3] <= t.bottom + 8 and g[1] < b.top, f"{g} box {b} text {t}")
            plus = tracker.user32.GetAncestor(tracker.user32.WindowFromPoint(
                tracker.wintypes.POINT(b.left + 22, (t.top + t.bottom) // 2)), tracker.GA_ROOT)
            check(f"{w}x{h}: the button beside the text line can be clicked", plus == hwnd,
                  f"{tracker._proc_name(tracker._pid_of(plus or 0))} {tracker.window_rect(plus or 0)}")
    finally:
        if tr is not None:
            tr.stop()
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}", flush=True)
    del qapp
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    sys.exit(main())
