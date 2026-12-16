"""Following the AI chat input boxes (Win32 + UI Automation): Claude desktop, claude.ai in a
browser, Claude Code in VS Code, the ChatGPT desktop app and chatgpt.com. Always follows the
supported window in the foreground."""

from __future__ import annotations

import ctypes
import queue
import time
from ctypes import wintypes
from dataclasses import dataclass, replace

import psutil
import uiautomation as auto
from PySide6.QtCore import QThread, Signal

import fieldreader
from i18n import t as tr
from winutil import (VK_A, VK_CONTROL, VK_END, VK_HOME, VK_RETURN, VK_V, clipboard_get_text,
                     clipboard_set_text, key_combo, type_char)

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
GA_ROOT = 2

INPUT_NAME = "Write your prompt to Claude"
INPUT_CLASS = "tiptap ProseMirror"
COMPOSER_CLASS = "rounded-composer"   # Tailwind class of the input box
SESSION_SUFFIX = ", rename session"   # end of the name of the conversation-title button in the header
PROJECT_REFRESH_S = 5.0               # the active project's name is read less often (tree walk)
POLL_S = 0.05            # window position (about 20 Hz; cheap Win32 call)
REFIND_S = 1.0           # searching a cheap tree again for a new input (UIA)
MEASURE_S = 0.2          # measuring the found box's position (one cheap UIA call)
PRUNE_S = 30.0           # closed windows leave the caches this often
ERROR_LIMIT = 3          # loop errors in a row before everything is reset
FIELD_POLL_S = 0.2       # reading the field's own text ("Ghost only" appearance; 1–3 ms)
FOCUS_POLL_S = 0.2       # watching the focused Claude box (= the active chat)


@dataclass(frozen=True)
class Target:
    """A supported Claude surface: which process, which input, which box.

    The input is identified by part of its class name (web UIs give class names a hash
    suffix, e.g. "messageInput_cKsPxg", so only the start is checked).
    """
    name: str
    processes: frozenset[str]
    input_class: str
    box_class: str
    title_contains: str = ""      # for a browser: only a tab with this in its title counts
    reads_project: bool = False   # the project name can be read from the header's breadcrumb
    # None: no regular re-search, only when the input has gone (big trees: VS Code 5000+ items,
    # chatgpt.com on any browser tab); otherwise the input is searched again every refind_s
    refind_s: float | None = REFIND_S
    search_depth: int = 40
    assistant: str = "Claude"     # whom the prompt goes to (shown in the panel's texts)
    # the input counts only inside the box: "ProseMirror" alone also matches other editors
    # (ChatGPT canvas, other sites), whose content a hand-over (Ctrl+A, Ctrl+V) would replace
    box_required: bool = False
    # reading the end of the conversation (next-prompt suggestions): the conversation container is
    # the input's ancestor with a class token starting with conv_class (else conv_up levels up);
    # busy_names: element names that mean the answer is still being written
    conv_class: str = ""
    conv_up: int = 8
    busy_names: tuple[str, ...] = ()


# ChatGPT (UIA probe of the desktop app, 2026-11-18): the input is an EditControl of class
# "ProseMirror" inside a box of class "ComposerLayoutBody-<hash>"; the web content's tree only
# exists after the window has been in the foreground (like Claude's app).
CHATGPT_INPUT_CLASS = "ProseMirror"
CHATGPT_BOX_CLASS = "ComposerLayoutBody-"
# conversation containers (UIA probes 2026-11-19): Claude's chat panel, Claude Code's chat, ChatGPT's
# scrolling thread (desktop and web); the "still answering" signs seen next to the input
CLAUDE_CONV_CLASS = "epitaxy-chat-panel"
CLAUDE_BUSY = ("Stop response",)                             # assumed (not probed yet)
CHATGPT_CONV_CLASS = "scrollContainer-"
CHATGPT_BUSY = ("Leállítás", "Stop streaming")               # "Leállítás" seen; English assumed
BROWSERS = frozenset({"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"})

# The order matters: the first match wins (a tab titled with both names stays claude.ai).
TARGETS: tuple[Target, ...] = (
    Target("Claude desktop", frozenset({"claude.exe"}), INPUT_CLASS, COMPOSER_CLASS,
           reads_project=True, conv_class=CLAUDE_CONV_CLASS, busy_names=CLAUDE_BUSY),
    # Assumption (2026-10-14, not verified): claude.ai's web UI uses the same input box as
    # the desktop app (which shows claude.ai in Electron).
    Target("claude.ai", BROWSERS,
           INPUT_CLASS, COMPOSER_CLASS, title_contains="Claude", reads_project=True,
           conv_class=CLAUDE_CONV_CLASS, busy_names=CLAUDE_BUSY),
    # 2026-10-14 UIA probe: EditControl "Message input", class "messageInput_…",
    # box "inputContainer_…" in Claude Code's webview
    Target("Claude Code (VS Code)", frozenset({"code.exe", "code - insiders.exe"}),
           "messageInput_", "inputContainer_", refind_s=None, search_depth=60,
           conv_class="chatContainer_", busy_names=("Claude is working",)),
    Target("ChatGPT desktop", frozenset({"chatgpt.exe"}), CHATGPT_INPUT_CLASS, CHATGPT_BOX_CLASS,
           assistant="ChatGPT", box_required=True, conv_class=CHATGPT_CONV_CLASS, busy_names=CHATGPT_BUSY),
    # 2026-11-18 UIA probe (Chrome): the same input and box as the desktop app. A named chat's
    # tab title is only the chat's name ("Advertising … - Google Chrome"), so any browser tab
    # that is not claude.ai counts: the panel shows only where ChatGPT's box is found, and the
    # search runs rarely (on switching to the window, then on the window's back-off).
    Target("chatgpt.com", BROWSERS, CHATGPT_INPUT_CLASS, CHATGPT_BOX_CLASS,
           assistant="ChatGPT", box_required=True, refind_s=None,
           conv_class=CHATGPT_CONV_CLASS, busy_names=CHATGPT_BUSY),
)


def assistant_of(target_name: str) -> str:
    """Whom the prompt goes to on the surface ("Claude" when unknown)."""
    return next((t.assistant for t in TARGETS if t.name == target_name), "Claude")


@dataclass
class State:
    """The input's last UIA measurement and the window rect at that time (physical pixels).

    The main thread computes the current input position from this and the fresh window rect
    (see project_input), so moving the window does not have to wait for a UIA call.
    """
    visible: bool = False
    hwnd: int = 0
    pid: int = 0
    input: tuple[int, int, int, int] | None = None
    measured_win: tuple[int, int, int, int] | None = None
    project: str = ""     # name of the active Claude project ("" = none / unreadable)
    target: str = ""      # which surface (Target.name), e.g. "Claude Code (VS Code)"
    # "Chameleon" only: the place of the field's first text line and its font (family, points)
    text: tuple[int, int, int, int] | None = None
    font: tuple[str, float] | None = None
    popup: bool = False   # a menu or dialog of the app is open where our text box would cover it


@dataclass(frozen=True)
class PassKey:
    """A key for the app's own field: virtual keys pressed together, or one character."""
    vks: tuple[int, ...] = ()
    char: str = ""


def project_text(st: State, win):
    """The text line's place in the window's current position (see project_input)."""
    return project_input(replace(st, input=st.text), win)


def project_input(st: State, win: tuple[int, int, int, int] | None):
    """Projects the measured input rect onto the window's current position.

    Exact offset when moving. An estimate when resizing (horizontally relative to the window's
    centre, vertically proportionally) until the new UIA measurement arrives.
    """
    if st.input is None or st.measured_win is None or win is None:
        return None
    l, t, r, b = st.input
    ol, ot, orr, ob = st.measured_win
    nl, nt, nr, nb = win
    ow, oh, nw, nh = orr - ol, ob - ot, nr - nl, nb - nt
    if (ow, oh) == (nw, nh) or ow <= 0 or oh <= 0:
        dx, dy = nl - ol, nt - ot
        return (l + dx, t + dy, r + dx, b + dy)
    width = max(120, min(r - l, nw - (ow - (r - l))))
    cx = nl + nw / 2 + ((l + r) / 2 - (ol + ow / 2))
    top = nt + (t - ot) * nh / oh
    return (int(cx - width / 2), int(top), int(cx + width / 2), int(top + (b - t)))


def window_rect(hwnd: int):
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return (r.left, r.top, r.right, r.bottom)


_window_rect = window_rect

dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                                         wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
DWMWA_EXTENDED_FRAME_BOUNDS = 9


def frame_rect(hwnd: int):
    """The window's VISIBLE frame (physical pixels). On Windows 10/11 GetWindowRect also includes
    the invisible resize border (2026-10-16 measurement: 7 px left, right and bottom; maximised
    11 px on every side, off screen). The outline needs the visible edge.
    If DWM gives no value, GetWindowRect is returned."""
    r = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r),
                                    ctypes.sizeof(r)) != 0 or r.right <= r.left:
        return window_rect(hwnd)
    return (r.left, r.top, r.right, r.bottom)


def _pid_of(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _title_of(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


_proc_names: dict[int, str] = {}


def _proc_name(pid: int) -> str:
    """Process name (lower case), cached per PID (queried at 20 Hz)."""
    if pid not in _proc_names:
        try:
            _proc_names[pid] = psutil.Process(pid).name().lower()
        except (psutil.Error, OSError):
            _proc_names[pid] = ""
    return _proc_names[pid]


def target_for(hwnd: int) -> Target | None:
    """Which supported surface the window belongs to (None if none)."""
    if not hwnd:
        return None
    name = _proc_name(_pid_of(hwnd))
    for t in TARGETS:
        if name in t.processes and (not t.title_contains or t.title_contains in _title_of(hwnd)):
            return t
    return None


def retarget(fg: int, hwnd: int, current: Target | None) -> Target | None:
    """The surface to switch to, or None (stay). Another supported window in the foreground is a
    switch; so is the same browser window showing another surface (a tab switch between
    claude.ai and chatgpt.com keeps the window handle, only the title changes)."""
    t = target_for(fg)
    if t is None or (fg == hwnd and t is current):
        return None
    return t


def find_log_line(target: str, seconds: float, found: bool, edits: int) -> str:
    """One --debug line per input search (edits = Edit candidates; -1 = the walk fallback ran)."""
    return f"[find] {target}: {seconds:.2f}s found={found} edits={edits}"


def back_to_foreground(fg: int, hwnd: int, prev_fg: int, title: str, prev_title: str) -> bool:
    """The tracked window is in the foreground again after another app, or its title changed
    (a tab switch in the same browser window): it deserves an attempt despite its back-off."""
    return fg == hwnd and (prev_fg != fg or title != prev_title)


def on_loop_error(streak: int, limit: int = ERROR_LIMIT) -> tuple[int, bool]:
    """-> (new streak, full reset?). A single error (an element that vanished mid-call) only drops
    the current input; only `limit` errors in a row reset the window and the state."""
    streak += 1
    return (0, True) if streak >= limit else (streak, False)


def prune_found(found: dict[int, tuple], alive) -> None:
    """Drops closed windows from the found-input cache (in place)."""
    for h in [h for h in found if not alive(h)]:
        del found[h]


class Backoff:
    """When to search a window again that has not yielded an input: 3 → 6 → 12 → … at most 60 s.
    A wide target (any browser tab may be chatgpt.com) then costs almost nothing on tabs that never
    have an input. Coming to the foreground gives one immediate attempt (the user may have just
    opened the chat), keeping the failure count."""

    STEPS = (3.0, 6.0, 12.0, 24.0, 48.0, 60.0)

    def __init__(self) -> None:
        self._next: dict[int, float] = {}
        self._fails: dict[int, int] = {}

    def due(self, hwnd: int, now: float) -> bool:
        return now >= self._next.get(hwnd, 0.0)

    def failed(self, hwnd: int, now: float) -> None:
        n = self._fails.get(hwnd, 0) + 1
        self._fails[hwnd] = n
        self._next[hwnd] = now + self.STEPS[min(n, len(self.STEPS)) - 1]

    def succeeded(self, hwnd: int) -> None:
        self._next.pop(hwnd, None)
        self._fails.pop(hwnd, None)

    def foreground(self, hwnd: int, now: float) -> None:
        self._next[hwnd] = now

    def soon(self, hwnd: int, now: float, delay: float) -> None:
        self._next[hwnd] = now + delay

    def prune(self, alive) -> None:
        for h in [h for h in self._next if not alive(h)]:
            self.succeeded(h)
        for h in [h for h in self._fails if not alive(h)]:
            self._fails.pop(h, None)


# a menu, list or dialog the app has opened over its page (ARIA roles)
POPUP_ROLES = frozenset({"menu", "listbox", "dialog", "alertdialog"})
BUTTON_ROWS, BUTTON_GAP = 200, 4              # px: the rows around the box; from a button to our text box
_EXPAND_STATE, _EXPANDED = 30070, 1           # UIA ExpandCollapseState property and its "expanded" value
_OPENERS = (auto.ControlType.ButtonControl, auto.ControlType.ComboBoxControl, auto.ControlType.MenuItemControl,
            auto.ControlType.SplitButtonControl)
SIDEBAR_MARGIN = 80         # px: texts further left than the input are the sidebar
CONV_POLL_S = 1.0            # reading the end of the conversation at most this often
LIST_KIDS = 8                # an element with more children than this is a list (of messages): step in
CONV_MAX_CALLS = 60          # at most this many UIA queries per read (Claude Code's chat has 6000+ items)
_TREE_CHILDREN, _TREE_DESCENDANTS = 2, 4      # UIA TreeScope values


def _conv_scope(inp, target: Target):
    """The conversation container above the input (by class token, else conv_up levels up)."""
    c, last = inp, inp
    for i in range(14):
        c = c.GetParentControl()
        if c is None:
            break
        last = c
        if target.conv_class and any(tok.startswith(target.conv_class)
                                     for tok in (c.ClassName or "").split()):
            return c
        if not target.conv_class and i + 1 == target.conv_up:
            return c
    return last if not target.conv_class else None


def _uia():
    """The comtypes IUIAutomation instance. `_AutomationClient` is an internal name of the
    uiautomation package (2.0.29), so this is the only place that touches it."""
    import uiautomation.uiautomation as _u
    return _u._AutomationClient.instance().IUIAutomation


def _find_all(win, control_type: int) -> list[tuple[object, str, str]]:
    """All elements of `control_type` under the window, as (element, class, name), in one native
    call with class and name cached. The uiautomation Compare search asks every element over COM
    one by one (2026-11-25: VS Code 23.3 s → 0.18 s, Claude desktop 2.1 s → 0.08 s)."""
    uia = _uia()
    req = uia.CreateCacheRequest()
    for prop in (auto.PropertyId.ClassNameProperty, auto.PropertyId.NameProperty):
        req.AddProperty(prop)
    cond = uia.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, control_type)
    return [(e, e.CachedClassName or "", e.CachedName or "")
            for e in _elements(win.Element.FindAllBuildCache(_TREE_DESCENDANTS, cond, req))]


def _with_rows(box):
    """The box with the button rows right above and below it: Claude desktop's model button is under its box."""
    high = box.BoundingRectangle.bottom - box.BoundingRectangle.top
    for _ in range(5):
        up = box.GetParentControl()
        if up is None or up.BoundingRectangle.bottom - up.BoundingRectangle.top > high + BUTTON_ROWS:
            break
        box = up
    return box


def _opened_in(box) -> bool:
    """Whether a button at the input box (model, effort, "+") has its menu open: the web page tells it
    (aria-expanded). One native call, about 3 ms."""
    box = _with_rows(box)
    uia = _uia()
    req = uia.CreateCacheRequest()
    req.AddProperty(auto.PropertyId.ControlTypeProperty)
    cond = uia.CreatePropertyCondition(_EXPAND_STATE, _EXPANDED)
    return any(e.CachedControlType in _OPENERS
               for e in _elements(box.Element.FindAllBuildCache(_TREE_DESCENDANTS, cond, req)))


def _buttons_of(box) -> list[tuple[int, int, int, int]]:
    """The rects of the buttons in the input box."""
    uia = _uia()
    req = uia.CreateCacheRequest()
    req.AddProperty(auto.PropertyId.BoundingRectangleProperty)
    cond = uia.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.ButtonControl)
    rects = [e.CachedBoundingRectangle for e in _elements(box.Element.FindAllBuildCache(_TREE_DESCENDANTS, cond, req))]
    return [(r.left, r.top, r.right, r.bottom) for r in rects if r.right > r.left and r.bottom > r.top]


def beside_buttons(line: tuple[int, int, int, int], buttons) -> tuple[int, int, int, int]:
    """The text line without its ends where the app has put buttons on it (Claude desktop's dictation)."""
    left, top, right, bottom = line
    middle = (left + right) // 2
    for l, t, r, b in buttons:
        if t < bottom and b > top and l < right and r > left:
            if l > middle:
                right = min(right, l - BUTTON_GAP)
            elif r < middle:
                left = max(left, r + BUTTON_GAP)
    return left, top, right, bottom


def pick_input(cands: list[tuple[object, str, str]], target: Target, has_box) -> object | None:
    """The first element (tree order) whose class contains the target's input class, and, where
    the target requires it, that sits inside the input box (`has_box(element)`)."""
    for el, cls, _name in cands:
        if cls and target.input_class in cls and (not target.box_required or has_box(el)):
            return el
    return None


def pick_session_button(cands: list[tuple[object, str, str]]) -> object | None:
    """The conversation-title button ("<title>, rename session") among the buttons."""
    return next((el for el, _cls, name in cands if name.endswith(SESSION_SUFFIX)), None)


def _wrap(el):
    return auto.Control.CreateControlFromElement(el)


def _uia_query():
    """(cache request: name, type, rect; "has a name" condition; true condition) for one read.
    One FindAllBuildCache call returns many elements with these already fetched: about 20× faster
    than asking each element (2026-11-19: Claude desktop 0.96 s → 0.10 s)."""
    uia = _uia()
    req = uia.CreateCacheRequest()
    for prop in (auto.PropertyId.NameProperty, auto.PropertyId.ControlTypeProperty,
                 auto.PropertyId.BoundingRectangleProperty):
        req.AddProperty(prop)
    named = uia.CreateNotCondition(uia.CreatePropertyCondition(auto.PropertyId.NameProperty, ""))
    return req, named, uia.CreateTrueCondition()


def _name_condition(names: tuple[str, ...]):
    """UIA condition: the element's name is one of `names` (None if there are none)."""
    uia = _uia()
    cond = None
    for n in names:
        c = uia.CreatePropertyCondition(auto.PropertyId.NameProperty, n)
        cond = c if cond is None else uia.CreateOrCondition(cond, c)
    return cond


def _elements(arr) -> list:
    return [arr.GetElement(i) for i in range(arr.Length)] if arr is not None else []


def read_conversation(inp, target: Target, max_depth: int = 6) -> tuple[str, bool] | None:
    """The end of the conversation above the input (at most nextprompt.TAIL_CHARS characters,
    top to bottom) and whether the answer is still being written; None if nothing was found or the
    UI changed meanwhile. Goes bottom-up: steps into lists (of messages) from their last item and
    fetches each item's named elements in one call, stopping once it has enough text, so a long
    chat costs about as much as a short one."""
    import nextprompt
    try:
        scope = _conv_scope(inp, target)
        if scope is None:
            return None
        ir = inp.BoundingRectangle
        box = ClaudeTracker._composer_box_ctrl(inp, target)
        br = box.BoundingRectangle if box is not None else ir
        req, named, true = _uia_query()
        texts: list[tuple[int, int, str]] = []
        seen: set[tuple[int, int, str]] = set()     # a text nested in a text has the same name and place
        busy = False
        chars = 0
        calls = [CONV_MAX_CALLS]

        def query(el, tree_scope: int, cond) -> list | None:
            calls[0] -= 1
            return _elements(el.FindAllBuildCache(tree_scope, cond, req)) if calls[0] >= 0 else None

        def take(e) -> bool:                  # False: enough text
            nonlocal busy, chars
            name = (e.CachedName or "").strip()
            if not name:
                return True
            if e.CachedControlType == auto.ControlType.TextControl:
                r = e.CachedBoundingRectangle
                key = (r.top, r.left, name)
                # by place in the conversation, not on the screen: scrolled-away messages, a monitor
                # above the main one and messages wider than the input count (side panels are skipped
                # whole in visit()); only the input box's own texts are left out
                in_box = br.left <= r.left < br.right and br.top <= r.top < br.bottom
                if r.bottom > r.top and not in_box and key not in seen:
                    seen.add(key)
                    texts.append(key)
                    chars += len(name) + 1
                    return chars < nextprompt.TAIL_CHARS
            return True

        def visit(el, kids: list, depth: int) -> bool:     # False: stop the whole read
            for k in reversed(kids):
                r = k.CachedBoundingRectangle
                if r.right <= r.left or r.bottom <= r.top:
                    continue                  # invisible: costs no query
                if r.left >= ir.right or r.right <= ir.left - SIDEBAR_MARGIN:
                    continue                  # a side panel outside the input's column
                if not take(k):
                    return False
                grand = query(k, _TREE_CHILDREN, true)
                if grand is None:
                    return False
                if len(grand) > LIST_KIDS and depth > 0:
                    if not visit(k, grand, depth - 1):
                        return False
                    continue
                desc = query(k, _TREE_DESCENDANTS, named)
                if desc is None:
                    return False
                for d in reversed(desc):
                    if not take(d):
                        return False
            return True

        root = scope.Element
        # the "still answering" sign: its own query, so it is found wherever it sits in the tree
        busy_cond = _name_condition(target.busy_names)
        if busy_cond is not None:
            hits = query(root, _TREE_DESCENDANTS, busy_cond) or []
            busy = any((h.CachedName or "").strip() in target.busy_names for h in hits)
        kids = query(root, _TREE_CHILDREN, true)
        if kids:
            visit(root, kids, max_depth)
    except Exception:
        return None
    if not texts:
        return None
    texts.reverse()        # collected bottom-up; the tree's order is the conversation's order
    tail = "\n".join(t for _y, _x, t in texts)
    return tail[-nextprompt.TAIL_CHARS:], busy


class ClaudeTracker(QThread):
    """Runs on its own thread, because UIA calls are slower than a UI frame."""

    changed = Signal(object)    # State
    delivered = Signal(bool, str)   # (success, message)
    conversation = Signal(str, str, bool)   # (window key, end of the conversation, still answering)
    field = Signal(str, str)        # (window key, the text in the app's own field)
    replaced = Signal(bool, str, object)    # (success, message, the field's text afterwards or None)
    focused = Signal(str, str)      # "Chameleon": the app's field has the keyboard (window key, its text)

    def __init__(self, own_pid: int, debug: bool = False):
        super().__init__()
        self._debug = debug
        self._own_pid = own_pid
        self._running = True
        self._measured_win = None
        self._text_rect = None
        self._project = ""
        self._force_measure = False
        self._jobs: queue.Queue[tuple[str, bool] | fieldreader.Replace] = queue.Queue()
        self._reading = False
        self._fielding = False
        self._covering = False
        self._popup = False
        self._metrics: dict[str, tuple] = {}    # target name -> fieldreader.metrics of its empty field
        self._last_field: tuple[str, str] | None = None

    def set_reading(self, on: bool) -> None:
        """Read the end of the conversation (for next-prompt suggestions) or not."""
        self._reading = on

    def set_field_reading(self, on: bool) -> None:
        """Read the text in the app's own field ("Ghost only" appearance) or not."""
        self._last_field = None                 # switched on again: the current text is sent again
        self._fielding = on

    def set_covering(self, on: bool) -> None:
        """"Chameleon": our own text box lies over the field, so reading goes on while it has the keyboard."""
        self._covering = on
        self._force_measure = True

    def _in_front(self, hwnd: int) -> bool:
        fg = user32.GetForegroundWindow()
        return fg == hwnd or (self._covering and bool(fg) and _pid_of(fg) == self._own_pid)

    def pass_key(self, job: PassKey) -> None:
        """Press a key in the app's own field."""
        self._jobs.put(job)

    def _press(self, inp, hwnd: int, job: PassKey) -> None:
        """The caller has already brought the window to the front (it has the right to)."""
        if inp is None:
            return
        try:
            inp.SetFocus()
        except Exception:
            return
        if user32.GetForegroundWindow() != hwnd:
            return
        if job.char:
            type_char(job.char)
        else:
            key_combo(*job.vks)

    def replace(self, job: fieldreader.Replace) -> None:
        """Change the text in the app's own field, without sending it."""
        self._jobs.put(job)

    def remeasure(self) -> None:
        """Re-measure the input in the next cycle (e.g. after a resize ends)."""
        self._force_measure = True

    def deliver(self, text: str, send: bool) -> None:
        """Hand text over to Claude's input box (send=True: also sends it with Enter)."""
        self._jobs.put((text, send))

    def _deliver(self, win, inp, text: str, send: bool) -> tuple[bool, str]:
        def place() -> str:
            key_combo(VK_CONTROL, VK_A)   # replace the box's previous content
            return ""
        return self._paste(win, inp, text, place, send)

    def _replace(self, win, inp, target_name: str, job: fieldreader.Replace) -> tuple[bool, str, str | None]:
        """A change in the app's own field. The field is read again first: if the user has typed
        since, nothing is touched. What cannot be placed exactly goes to the clipboard instead."""
        if win is None or inp is None:
            return False, tr("t_no_input"), None
        if fieldreader.read(inp, target_name) != job.expected:
            return False, tr("t_field_changed"), None
        if job.op == "all" and job.expected and fieldreader.has_chip(inp):
            return self._only_copy(job.text)
        copy = False

        def place() -> str:
            nonlocal copy
            if fieldreader.read(inp, target_name) != job.expected:   # typed while we took the focus
                return tr("t_field_changed")
            if job.op == "replace":
                copy = not fieldreader.select_part(inp, job.find)
                return tr("t_field_copied") if copy else ""
            key_combo(VK_CONTROL, {"append": VK_END, "prepend": VK_HOME}.get(job.op, VK_A))
            return ""
        ok, msg = self._paste(win, inp, job.text, place, False)
        if copy:
            return self._only_copy(job.text)
        return ok, msg, fieldreader.read(inp, target_name) if ok else None

    @staticmethod
    def _only_copy(text: str) -> tuple[bool, str, None]:
        try:
            clipboard_set_text(text)
        except RuntimeError as exc:
            return False, tr("t_error", err=exc), None
        return False, tr("t_field_copied"), None

    @staticmethod
    def _paste(win, inp, text: str, place, send: bool) -> tuple[bool, str]:
        """Focus, `place()` (puts the cursor or the selection; returns a message to stop), paste."""
        if win is None or inp is None:
            return False, tr("t_no_input")
        try:
            backup = clipboard_get_text()
        except RuntimeError:
            backup = None
        try:
            clipboard_set_text(text)
            win.SetActive()
            time.sleep(0.2)
            inp.SetFocus()
            time.sleep(0.2)
            fg = user32.GetForegroundWindow()
            if not fg or _pid_of(fg) != win.ProcessId:
                return False, tr("t_no_focus")
            if stop := place():
                return False, stop
            key_combo(VK_CONTROL, VK_V)
            time.sleep(0.4)               # Chromium pastes it asynchronously
            if send:
                key_combo(VK_RETURN)
                time.sleep(0.3)
            return True, tr("t_sent") if send else tr("t_pasted")
        except Exception as exc:
            return False, tr("t_error", err=exc)
        finally:
            if backup is not None:
                try:
                    clipboard_set_text(backup)
                except RuntimeError:
                    pass

    def stop(self) -> None:
        self._running = False
        self.wait(2000)

    # -- search ---------------------------------------------------------
    @staticmethod
    def _find_input(win, target: Target):
        """-> (input or None, number of Edit candidates; -1 when the walk fallback ran)."""
        try:
            cands = _find_all(win, auto.ControlType.EditControl)
        except Exception:
            return ClaudeTracker._find_input_walk(win, target), -1
        el = pick_input(cands, target,
                        lambda e: ClaudeTracker._composer_box_ctrl(_wrap(e), target) is not None)
        return (_wrap(el) if el is not None else None), len(cands)

    @staticmethod
    def _find_input_walk(win, target: Target):
        """The old element-by-element search: only a fallback if the native call fails."""
        ctrl = win.EditControl(searchDepth=target.search_depth,
                               Compare=lambda c, _d: target.input_class in (c.ClassName or "")
                               and (not target.box_required
                                    or ClaudeTracker._composer_box_ctrl(c, target) is not None))
        return ctrl if ctrl.Exists(0, 0) else None

    @classmethod
    def _is_input(cls, c, target: Target) -> bool:
        if c.ControlTypeName != "EditControl" or target.input_class not in (c.ClassName or ""):
            return False
        return not target.box_required or cls._composer_box_ctrl(c, target) is not None

    @classmethod
    def _focused_input(cls, hwnd: int, target: Target):
        """The Claude input that has keyboard focus in the foreground `hwnd` window, or None.

        This is the chat the user is working in. In VS Code there can be several Claude
        Code inputs at once (editor tabs, side bar), and on a tab switch Claude Code
        focuses the input (2026-10-31 measurement)."""
        if user32.GetForegroundWindow() != hwnd:
            return None
        c = auto.GetFocusedControl()
        return c if c is not None and cls._is_input(c, target) else None

    @staticmethod
    def _popup_open(hwnd: int, inp, box) -> bool:
        """"Chameleon": is a menu or dialog of the app open at the input box? Such menus open upwards,
        over the text line, and belong to the page, so our window would always lie on them."""
        try:
            if box is not None and _opened_in(box):
                return True
            if user32.GetForegroundWindow() != hwnd:
                return False
            b, c = (box or inp).BoundingRectangle, auto.GetFocusedControl()
            for _ in range(12):
                if c is None or (box is not None and auto.ControlsAreSame(c, box)):
                    return False
                if c.Element.CurrentAriaRole in POPUP_ROLES:
                    r = c.BoundingRectangle
                    return r.left < b.right and r.right > b.left
                c = c.GetParentControl()
        except Exception:
            pass                                # gone meanwhile: the next look tells
        return False

    @classmethod
    def _beside_cover(cls, inp, hwnd: int, target: Target):
        """Like _input_at, while our cover lies on the input: what is visible in the rest of the box?
        The input itself if it is still this box, False for other content, None if undecidable."""
        box = cls._composer_box_ctrl(inp, target)
        if box is None:
            return None
        r, b = inp.BoundingRectangle, box.BoundingRectangle
        mx, my = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        for x, y, room in ((mx, (r.bottom + b.bottom) // 2, b.bottom - r.bottom),
                           ((b.left + r.left) // 2, my, r.left - b.left),
                           ((r.right + b.right) // 2, my, b.right - r.right)):
            top = user32.WindowFromPoint(wintypes.POINT(x, y)) if room >= 8 else 0
            if not top or user32.GetAncestor(top, GA_ROOT) != hwnd:
                continue
            c = auto.ControlFromPoint(x, y)
            for _ in range(10):
                if c is None:
                    break
                if target.box_class in (c.ClassName or ""):
                    return inp if auto.ControlsAreSame(c, box) else False
                c = c.GetParentControl()
            return False
        return None

    @classmethod
    def _input_at(cls, inp, hwnd: int, target: Target):
        """What is visible in the middle of the input: the Claude input (possibly another chat's),
        False (other content: the input of a hidden tab), or None (undecidable: our own panel
        or another window covers it). A hidden VS Code tab's element returns its OLD position
        (non-zero size, IsOffscreen = False; 2026-10-31 measurement), so the rect is not enough."""
        r = inp.BoundingRectangle
        if r.right - r.left <= 0 or r.bottom - r.top <= 0:
            return False
        pt = wintypes.POINT((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        top = user32.WindowFromPoint(pt)
        if not top or user32.GetAncestor(top, GA_ROOT) != hwnd:
            return None
        c = auto.ControlFromPoint(pt.x, pt.y)
        if c is None:
            return None
        for _ in range(6):          # ProseMirror's paragraph is a child of the input
            if cls._is_input(c, target):
                return c
            c = c.GetParentControl()
            if c is None:
                break
        return False

    @staticmethod
    def _read_project(win) -> str:
        """The active Claude project's name from the header's breadcrumb ("Project / Conversation").

        The conversation title is a button named "<title>, rename session"; the project name is
        the text to its left, before the "/" separator. If there is no "/" (a chat outside a
        project, or a new chat), it returns an empty text. Empty on errors too: this is only a
        convenience feature.
        """
        try:
            el = pick_session_button(_find_all(win, auto.ControlType.ButtonControl))
            if el is None:
                return ""
            btn = _wrap(el)
            b = btn.BoundingRectangle
            scope = btn
            for _ in range(3):
                scope = scope.GetParentControl() or scope
            row = []
            for c, _d in auto.WalkControl(scope, maxDepth=8):
                if c.ControlTypeName != "TextControl":
                    continue
                r = c.BoundingRectangle
                if r.right <= b.left + 2 and abs((r.top + r.bottom) / 2 - (b.top + b.bottom) / 2) < 12:
                    row.append((r.left, c.Name.strip()))
            row.sort()
            # the element nearest to the button must be "/", the project name before it
            if len(row) >= 2 and row[-1][1] == "/" and row[-2][1] not in ("", "/"):
                return row[-2][1]
        except Exception:
            pass
        return ""

    @staticmethod
    def _composer_box_ctrl(inp, target: Target):
        """The element of the whole input box (text row + button row), or None.

        The editable row is only part of the box; the panel has to cover the whole of it.
        """
        c = inp
        for _ in range(8):
            c = c.GetParentControl()
            if c is None:
                break
            if target.box_class in (c.ClassName or ""):
                return c
        return None

    @staticmethod
    def _box_rect(inp, box) -> tuple[int, int, int, int] | None:
        """The box's rect; if the box was not found (the UI changed), it is estimated from the
        text row. None if the element no longer exists or is not visible (0 size)."""
        r = (box or inp).BoundingRectangle
        if r.right - r.left <= 0 or r.bottom - r.top <= 0:
            return None
        if box is not None:
            return (r.left, r.top, r.right, r.bottom)
        return (r.left - 16, r.top - 12, r.right + 8, r.bottom + 48)

    # -- main loop ------------------------------------------------------
    def run(self) -> None:
        with auto.UIAutomationInitializerInThread():
            win = inp = box = None
            hwnd = 0
            target: Target | None = None
            found: dict[int, tuple] = {}     # hwnd -> (inp, box): no new search when switching back
            backoff = Backoff()
            streak, last_prune = 0, 0.0
            prev_fg, prev_title = 0, ""
            last_find = last_measure = last_project = last_focus = last_field = 0.0
            next_conv = 0.0
            last_state = State()
            input_rect = None
            while self._running:
                now = time.time()
                try:
                    if now - last_prune > PRUNE_S:
                        last_prune = now
                        prune_found(found, user32.IsWindow)
                        backoff.prune(user32.IsWindow)
                    # 1) switch to the supported window that came to the foreground (our own panel does not count)
                    fg = user32.GetForegroundWindow()
                    if fg and _pid_of(fg) != self._own_pid:
                        t = retarget(fg, hwnd, target)
                        if t is not None:
                            if win is not None and inp is not None and fg != hwnd:
                                found[hwnd] = (inp, box)
                            win, target, hwnd = auto.ControlFromHandle(fg), t, fg
                            inp, box = found.pop(fg, (None, None))
                            input_rect, self._measured_win, self._project = None, None, ""
                            self._text_rect, self._popup = None, False
                            last_find, last_project = 0.0, 0.0
                            backoff.foreground(fg, now)
                            self._force_measure = True
                        # the same window back from another app, or a tab switch inside it
                        # (retarget sees no switch then): one immediate attempt too
                        title = _title_of(fg) if fg == hwnd else ""
                        if hwnd and back_to_foreground(fg, hwnd, prev_fg, title, prev_title):
                            backoff.foreground(hwnd, now)
                        prev_fg, prev_title = fg, title
                    if win is not None and not user32.IsWindow(hwnd):
                        found.pop(hwnd, None)
                        win = inp = box = input_rect = target = None
                        hwnd = 0
                    if win is not None:
                        if target.reads_project and now - last_project > PROJECT_REFRESH_S:
                            last_project = now
                            self._project = self._read_project(win)
                        # 1b) the focused Claude input is the active chat: switch to it (in VS Code
                        #     several tabs or panels; the old element would give the hidden tab's old position, and
                        #     would bring that tab forward when sending)
                        if now - last_focus > FOCUS_POLL_S:
                            last_focus = now
                            f = self._focused_input(hwnd, target)
                            popup = self._covering and inp is not None and self._popup_open(hwnd, inp, box)
                            if popup != self._popup:    # told at once: the steps below can take a second
                                self._popup = popup
                                last_state = self._state(hwnd, input_rect, target)
                                self.changed.emit(last_state)
                            if f is not None and self._covering and not self._popup:
                                self.focused.emit(f"{target.name}:{hwnd}", fieldreader.read(f, target.name) or "")
                            if f is not None and (inp is None or not auto.ControlsAreSame(f, inp)):
                                inp, box = f, self._composer_box_ctrl(f, target)
                                last_find = now
                                backoff.succeeded(hwnd)
                                self._force_measure = True
                        # 2) input search: while the input is missing, on the window's back-off;
                        #    regularly in a cheap tree (Claude builds a new element for a new chat)
                        if (inp is None and backoff.due(hwnd, now)) or \
                                (inp is not None and target.refind_s is not None
                                 and now - last_find > target.refind_s):
                            last_find = now
                            t0 = time.perf_counter()
                            inp, n = self._find_input(win, target)
                            if self._debug:
                                print(find_log_line(target.name, time.perf_counter() - t0,
                                                    inp is not None, n), flush=True)
                            box = self._composer_box_ctrl(inp, target) if inp is not None else None
                            if inp is None:
                                backoff.failed(hwnd, now)
                            else:
                                backoff.succeeded(hwnd)
                            self._force_measure = True
                        # 3) updating the found box's position (cheap)
                        if inp is not None and (self._force_measure or now - last_measure > MEASURE_S):
                            last_measure = now
                            self._force_measure = False
                            input_rect = self._box_rect(inp, box)
                            if input_rect is not None and target.refind_s is None and not self._popup:
                                # no regular search in an expensive tree: whether the kept element is
                                # still valid is decided by the content visible at its position
                                seen = self._input_at(inp, hwnd, target)
                                if seen is None and self._covering:
                                    seen = self._beside_cover(inp, hwnd, target)
                                if seen is False:
                                    input_rect = None
                                    backoff.soon(hwnd, now, 2.0)            # search again in 2 s
                                elif seen is not None and not auto.ControlsAreSame(seen, inp):
                                    inp, box = seen, self._composer_box_ctrl(seen, target)
                                    input_rect = self._box_rect(inp, box)
                            if input_rect is None:          # gone or hidden: search again
                                inp = box = None
                            else:
                                self._measured_win = _window_rect(hwnd)
                                if self._covering:
                                    self._text_rect = self._text_area(inp, target)
                                    if self._text_rect and box is not None:
                                        self._text_rect = beside_buttons(self._text_rect, _buttons_of(box))
                        # 4) the end of the conversation (next-prompt suggestions): only for the
                        #    foreground window; a slow read is repeated less often
                        if self._reading and inp is not None and now >= next_conv and self._in_front(hwnd):
                            t0 = time.time()
                            res = read_conversation(inp, target)
                            next_conv = time.time() + max(CONV_POLL_S, 4 * (time.time() - t0))
                            if res is not None:
                                self.conversation.emit(f"{target.name}:{hwnd}", res[0], res[1])
                        # 5) the field's own text ("Ghost only", "Chameleon"): only in the foreground window
                        if (self._fielding and inp is not None and now - last_field > FIELD_POLL_S
                                and self._in_front(hwnd)):
                            last_field = now
                            text = fieldreader.read(inp, target.name)
                            got = (f"{target.name}:{hwnd}", text)
                            if text is not None and got != self._last_field:
                                self._last_field = got
                                self.field.emit(*got)
                    state = self._state(hwnd, input_rect, target)
                    streak = 0
                except Exception:
                    # the element was lost: search for the input again; only repeated errors (the UI
                    # restarted) drop the window too. Other windows' cached inputs stay.
                    streak, full = on_loop_error(streak)
                    inp = box = input_rect = None
                    if full:
                        found.pop(hwnd, None)
                        win = target = None
                        hwnd = 0
                    try:
                        state = self._state(hwnd, None, target)
                    except Exception:
                        state = State()
                if state != last_state:
                    last_state = state
                    self.changed.emit(state)
                try:
                    job = self._jobs.get(timeout=POLL_S)
                except queue.Empty:
                    continue
                if isinstance(job, PassKey):
                    self._press(inp, hwnd, job)
                elif isinstance(job, fieldreader.Replace):
                    ok, msg, after = self._replace(win, inp, target.name if target else "", job)
                    if after is not None:          # the panel gets it with the result
                        self._last_field = (f"{target.name}:{hwnd}", after)
                    self.replaced.emit(ok, msg, after)
                else:
                    self.delivered.emit(*self._deliver(win, inp, *job))

    def _text_area(self, inp, target: Target) -> tuple[int, int, int, int] | None:
        """The place of the field's first text line. Its distance from the field's edges is measured
        while the field is empty, and kept for this app."""
        if fieldreader.read(inp, target.name) == "" and (m := fieldreader.metrics(inp)):
            self._metrics[target.name] = m
        if target.name not in self._metrics:
            return None
        (left, top, right, bottom), _font = self._metrics[target.name]
        r = inp.BoundingRectangle
        return (r.left + left, r.top + top, r.right - right, r.bottom - bottom)

    def _state(self, hwnd: int, input_rect, target: Target | None) -> State:
        pid = _pid_of(hwnd) if hwnd else 0
        name = target.name if target else ""
        if not hwnd or user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
            return State(hwnd=hwnd, pid=pid, target=name)
        fg = user32.GetForegroundWindow()
        fg_pid = _pid_of(fg) if fg else 0
        active = fg == hwnd or fg_pid == self._own_pid
        ok = input_rect is not None and self._measured_win is not None
        return State(visible=active and ok, hwnd=hwnd, pid=pid,
                     input=input_rect if ok else None,
                     measured_win=self._measured_win if ok else None,
                     project=self._project, target=name,
                     text=self._text_rect if ok and self._covering else None,
                     font=self._metrics[name][1] if self._covering and name in self._metrics else None,
                     popup=ok and self._covering and self._popup)
