"""Live check of reading and changing the chat app's own field ("Ghost only"), in an Edge window of its own.

Opens a local page that looks like claude.ai to the tracker (title, class names), with several
paragraphs, a blank line and a mention, and runs the real tracker on it. For about 20 seconds it takes the
keyboard focus: do not type meanwhile. Nothing is sent anywhere and no other window is touched.

Run:
    python tests/live_field_replace.py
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

import uiautomation as auto  # noqa: E402

import fieldreader as fr  # noqa: E402
import tracker  # noqa: E402

EDGE = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
NAME = "Claude PBTEST"
PAGE = f"""<!DOCTYPE html><meta charset=utf-8><title>{NAME}</title><body style="font:16px sans-serif">
<div class="rounded-composer" style="border:1px solid #999;padding:12px;margin-top:160px">
<div contenteditable role="textbox" class="tiptap ProseMirror" style="min-height:120px">
<p>First shrot line</p><p><br class="ProseMirror-trailingBreak"></p>
<p>see <span contenteditable="false" class="mention">@file.py</span> and the secnod part</p></div></div>"""
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pb_live_"))
    (tmp / "p.html").write_text(PAGE, encoding="utf-8")
    proc = subprocess.Popen([str(EDGE), f"--user-data-dir={tmp / 'edge'}", "--no-first-run",
                             "--force-renderer-accessibility", f"--app={(tmp / 'p.html').as_uri()}",
                             "--window-size=700,500"])
    try:
        with auto.UIAutomationInitializerInThread():
            win = auto.WindowControl(searchDepth=1, SubName=NAME)
            if not win.Exists(15):
                print("The test window did not open.")
                return 1
            time.sleep(2)
            target = tracker.target_for(win.NativeWindowHandle)
            check("the page counts as claude.ai", target is not None and target.name == "claude.ai")
            tr = tracker.ClaudeTracker(os.getpid())
            inp, _n = tr._find_input(win, target)
            name = target.name

            def text() -> str:
                return fr.read(inp, name) or ""

            def blank_and_mention() -> bool:
                nodes = [c for c, _d in auto.WalkControl(inp, maxDepth=6)]
                return any("trailingBreak" in (c.ClassName or "") for c in nodes) and "@file.py" in text()

            start = text()
            check("read", start == "First shrot line\nsee @file.py and the secnod part", repr(start))
            ok, msg, after = tr._replace(win, inp, name, fr.Replace(start, "replace", "short", "shrot"))
            check("a fix in the first paragraph", ok and after == start.replace("shrot", "short"), f"{msg} {after!r}")
            now = text()
            ok, msg, after = tr._replace(win, inp, name, fr.Replace(now, "replace", "second", "secnod"))
            check("a fix after a blank line and a mention", ok and after == now.replace("secnod", "second"),
                  f"{msg} {after!r}")
            check("the blank line and the mention are still there", blank_and_mention())
            now = text()
            ok, msg, after = tr._replace(win, inp, name, fr.Replace(now, "append", " Added."))
            check("append", ok and after == now + " Added.", f"{msg} {after!r}")
            now = text()
            ok, msg, after = tr._replace(win, inp, name, fr.Replace(now, "prepend", "/skill "))
            check("prepend", ok and after == "/skill " + now, f"{msg} {after!r}")
            now = text()
            ok, _m, _a = tr._replace(win, inp, name, fr.Replace("something older", "all", "WRONG"))
            check("a stale change touches nothing", not ok and text() == now)
            ok, msg, after = tr._replace(win, inp, name, fr.Replace(now, "all", "One\nTwo"))
            check("the whole text", (ok and after.replace("\n\n", "\n") == "One\nTwo"), f"{msg} {after!r}")
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
