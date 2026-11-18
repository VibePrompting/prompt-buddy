"""ChatGPT surfaces: the ChatGPT desktop app and chatgpt.com in a browser, next to Claude's.

Checks the target matching (process and window title), the input and box recognition with fake
UIA elements (classes from the 2026-11-18 UIA probe of the ChatGPT desktop app), the assistant name
in the panel texts, no Claude skill suggestions there, the surface note for the model, and the
mode remembered per surface.

Run:
    python tests/test_chatgpt_target.py

No API calls; the panel is built without a screen (offscreen) with a temporary vault and settings.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_chatgpt_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import i18n  # noqa: E402
import modes  # noqa: E402
import recommender  # noqa: E402
import tracker  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class El:
    """Fake UIA element: type, class, parent."""

    def __init__(self, ctype: str, cls: str, parent: "El | None" = None) -> None:
        self.ControlTypeName, self.ClassName, self._parent = ctype, cls, parent

    def GetParentControl(self):
        return self._parent


def target_name(proc: str, title: str) -> str | None:
    orig = (tracker._pid_of, tracker._proc_name, tracker._title_of)
    tracker._pid_of = lambda _h: 1
    tracker._proc_name = lambda _p: proc
    tracker._title_of = lambda _h: title
    try:
        t = tracker.target_for(42)
        return t.name if t else None
    finally:
        tracker._pid_of, tracker._proc_name, tracker._title_of = orig


def test_targets() -> None:
    print("Which surface")
    check("ChatGPT desktop app", target_name("chatgpt.exe", "ChatGPT") == "ChatGPT desktop")
    check("chatgpt.com in Chrome", target_name("chrome.exe", "Release notes - ChatGPT") == "chatgpt.com")
    check("chatgpt.com in Edge", target_name("msedge.exe", "ChatGPT") == "chatgpt.com")
    check("claude.ai unchanged", target_name("chrome.exe", "Notes - Claude") == "claude.ai")
    check("title with both: claude.ai wins (first match)",
          target_name("chrome.exe", "ChatGPT vs Claude - Claude") == "claude.ai")
    check("Claude desktop unchanged", target_name("claude.exe", "Claude") == "Claude desktop")
    # 2026-11-18 probe: a named chatgpt.com chat's tab title is only the chat's name
    check("a named chatgpt.com chat (title without ChatGPT)",
          target_name("chrome.exe", "Advertising Real Estate Hungary - Google Chrome") == "chatgpt.com")
    check("another browser tab: only the ChatGPT box is looked for (nothing shows without it)",
          target_name("chrome.exe", "News") == "chatgpt.com")
    web = next(t for t in tracker.TARGETS if t.name == "chatgpt.com")
    check("any browser tab: the input is searched rarely (expensive tree)", web.refind_s is None)
    check("not a browser: none", target_name("notepad.exe", "ChatGPT notes") is None)

    print("Tab switch in the same window")

    def retarget(proc: str, title: str, fg: int, hwnd: int, current: str | None) -> str | None:
        orig = (tracker._pid_of, tracker._proc_name, tracker._title_of)
        tracker._pid_of = lambda _h: 1
        tracker._proc_name = lambda _p: proc
        tracker._title_of = lambda _h: title
        try:
            cur = next((t for t in tracker.TARGETS if t.name == current), None)
            t = tracker.retarget(fg, hwnd, cur)
            return t.name if t else None
        finally:
            tracker._pid_of, tracker._proc_name, tracker._title_of = orig

    check("ChatGPT tab -> Claude tab in the same window: switch to claude.ai",
          retarget("chrome.exe", "Notes - Claude", 7, 7, "chatgpt.com") == "claude.ai")
    check("Claude tab -> another tab in the same window: switch to chatgpt.com",
          retarget("chrome.exe", "My chat - Google Chrome", 7, 7, "claude.ai") == "chatgpt.com")
    check("same window, same surface: no switch",
          retarget("chrome.exe", "Notes - Claude", 7, 7, "claude.ai") is None)
    check("another window: switch", retarget("chatgpt.exe", "ChatGPT", 8, 7, "claude.ai") == "ChatGPT desktop")
    check("unsupported window: no switch", retarget("notepad.exe", "x", 8, 7, "claude.ai") is None)
    check("assistant names", tracker.assistant_of("ChatGPT desktop") == tracker.assistant_of("chatgpt.com")
          == "ChatGPT" and tracker.assistant_of("Claude desktop") == "Claude"
          and tracker.assistant_of("") == "Claude")

    print("Input and box (UIA probe classes)")
    t = next(x for x in tracker.TARGETS if x.name == "ChatGPT desktop")
    box = El("GroupControl", "ComposerLayoutBody-uBBf1A", El("GroupControl", "relative"))
    inp = El("EditControl", "ProseMirror", box)
    T = tracker.ClaudeTracker
    check("the ProseMirror edit is the input", T._is_input(inp, t))
    check("a ProseMirror paragraph is not", not T._is_input(El("TextControl", "ProseMirror-trailingBreak", inp), t))
    check("the composer box is found", T._composer_box_ctrl(inp, t) is box)
    canvas = El("EditControl", "ProseMirror", El("GroupControl", "canvas-document", El("GroupControl", "main")))
    check("a ProseMirror editor outside the composer (canvas, other sites) is not the input",
          not T._is_input(canvas, t))
    claude = next(x for x in tracker.TARGETS if x.name == "Claude desktop")
    check("Claude's input still needs no box ancestor",
          T._is_input(El("EditControl", "tiptap ProseMirror", None), claude))
    web = next(x for x in tracker.TARGETS if x.name == "chatgpt.com")
    check("the web target uses the same classes", (web.input_class, web.box_class) == (t.input_class, t.box_class))
    check("Claude's input class is not ChatGPT's", "tiptap" not in t.input_class)

    print("Suggestions and the model's surface note")
    check("no Claude skill suggestions on ChatGPT",
          recommender.surface_of("ChatGPT desktop") == recommender.surface_of("chatgpt.com") == "")
    note = modes.with_target("MODE", "ChatGPT desktop")
    check("the model is told the prompt goes to ChatGPT", note.startswith("MODE") and "ChatGPT" in note, note)
    check("same note on chatgpt.com", modes.with_target("", "chatgpt.com") == modes.TARGET_NOTES["chatgpt.com"])
    check("default mode on ChatGPT: General", modes.TARGET_DEFAULT_MODE.get("ChatGPT desktop") is None)


def test_panel() -> None:
    print("Panel texts and mode memory (offscreen)")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    vault_dir = TMP / "vault"
    vault_dir.mkdir()
    cfg = config.load()
    cfg.update({"vault_path": str(vault_dir), "mode": "offline", "complete_mode": "off",
                "ui_lang": "en", "prompt_mode": modes.GENERAL, "target_modes": {}})
    i18n.set_language("en")
    panel = app.InputPanel(lambda *_a: None, cfg)
    check("before any surface: Claude", "Claude" in panel.edit.placeholderText(), panel.edit.placeholderText())
    panel.set_target("ChatGPT desktop")
    check("placeholder names ChatGPT", "ChatGPT" in panel.edit.placeholderText()
          and "Claude" not in panel.edit.placeholderText(), panel.edit.placeholderText())
    panel.set_pending({"id": "s1", "final_text": "Write a summary"})
    check("feedback question names ChatGPT", "ChatGPT" in panel.fb_label.text(), panel.fb_label.text())
    panel._show_tab(1)
    check("saved-prompts hint names ChatGPT", "ChatGPT" in panel.status.text(), panel.status.text())
    panel._show_tab(0)
    panel.set_target("Claude desktop")
    check("back on Claude: Claude again", "Claude" in panel.edit.placeholderText()
          and "ChatGPT" not in panel.edit.placeholderText(), panel.edit.placeholderText())
    i18n.set_language("hu")
    panel.retranslate()
    panel.set_target("ChatGPT desktop")
    check("Hungarian placeholder names ChatGPT", "ChatGPT" in panel.edit.placeholderText(),
          panel.edit.placeholderText())
    i18n.set_language("en")
    panel._select_mode("elemzes")
    panel.set_target("Claude Code (VS Code)")
    panel.set_target("ChatGPT desktop")
    check("ChatGPT remembers its own mode", cfg["prompt_mode"] == "elemzes"
          and cfg["target_modes"].get("ChatGPT desktop") == "elemzes", str(cfg["target_modes"]))
    panel.close()
    qapp.processEvents()


def main() -> int:
    test_targets()
    test_panel()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
