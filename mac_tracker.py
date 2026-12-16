"""Following the AI chat input boxes on macOS (Accessibility API): the counterpart of tracker.py.

Supported: the Claude desktop app, claude.ai and chatgpt.com in a browser, and Claude Code in VS Code.
The ChatGPT desktop app is a native app on macOS, without the web page's class names: not supported.
"""

from __future__ import annotations

import queue
import time

from AppKit import NSRunningApplication
from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                 AXUIElementSetAttributeValue, AXUIElementSetMessagingTimeout, AXValueCreate,
                                 AXValueGetValue, kAXValueCFRangeType, kAXValueCGPointType, kAXValueCGSizeType)
from PySide6.QtCore import QThread, QTimer, Signal

import fieldreader
import nextprompt
from i18n import t as tr
from mac_util import (VK_A, VK_CONTROL, VK_END, VK_HOME, VK_RETURN, VK_V, activate_pid, clipboard_get_text,  # noqa: F401
                      clipboard_set_text, frame_rect, front_pid, front_window, key_combo, trusted, type_char,
                      window_rect)
from surfaces import (ERROR_LIMIT, FIELD_POLL_S, FOCUS_POLL_S, MEASURE_S, POLL_S, TARGETS, Backoff, PassKey,
                      State, Target)

# the app's name on macOS -> its process name in surfaces.TARGETS
APPS = {"claude": "claude.exe", "code": "code.exe", "visual studio code": "code.exe",
        "code - insiders": "code - insiders.exe", "google chrome": "chrome.exe", "chromium": "chrome.exe",
        "microsoft edge": "msedge.exe", "firefox": "firefox.exe", "brave browser": "brave.exe",
        "opera": "opera.exe", "vivaldi": "vivaldi.exe", "safari": "chrome.exe", "arc": "chrome.exe"}
MAX_NODES = 6000        # one search looks at this many elements at most
SEARCH_S = 2.5          # … and takes this long at most
CONV_NODES = 500        # reading the end of the conversation
FONT_OF_LINE = 1.45     # a web text line is about this many times as high as its font


# -- accessibility elements -----------------------------------------------------
def attr(el, name: str):
    err, value = AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


def frame(el) -> tuple[int, int, int, int] | None:
    """(left, top, right, bottom); None if it is gone or has no size."""
    pos, size = attr(el, "AXPosition"), attr(el, "AXSize")
    if pos is None or size is None:
        return None
    ok1, p = AXValueGetValue(pos, kAXValueCGPointType, None)
    ok2, s = AXValueGetValue(size, kAXValueCGSizeType, None)
    if not (ok1 and ok2) or s.width <= 0 or s.height <= 0:
        return None
    return (round(p.x), round(p.y), round(p.x + s.width), round(p.y + s.height))


def classes(el) -> str:
    return " ".join(str(c) for c in attr(el, "AXDOMClassList") or ())


def _name(pid: int) -> str:
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return str(app.localizedName() or "").lower() if app else ""


def target_for(name: str, title: str) -> Target | None:
    proc = APPS.get(name, "")
    return next((t for t in TARGETS if proc in t.processes and t.title_contains in title), None)


def box_of(inp, target: Target):
    c = inp
    for _ in range(10):
        c = attr(c, "AXParent")
        if c is None:
            return None
        if target.box_class in classes(c):
            return c
    return None


def is_input(el, target: Target) -> bool:
    return attr(el, "AXRole") in ("AXTextArea", "AXTextField") and target.input_class in classes(el) \
        and (not target.box_required or box_of(el, target) is not None)


def find_input(win, target: Target):
    """The first input of the surface in the window, level by level."""
    level, seen, end = [win], 0, time.monotonic() + SEARCH_S
    while level:
        below = []
        for el in level:
            for c in attr(el, "AXChildren") or ():
                seen += 1
                if seen > MAX_NODES or time.monotonic() > end:
                    return None
                if is_input(c, target):
                    return c
                below.append(c)
        level = below
    return None


def read_field(inp, target_name: str) -> str | None:
    value = attr(inp, "AXValue")
    return None if value is None else fieldreader.clean(str(value), target_name)


def metrics(inp):
    """Like fieldreader.metrics, of an empty field. macOS does not tell an empty field's font: the size
    is estimated from the height of its line."""
    r = frame(inp)
    if r is None:
        return None
    c = next((f for k in attr(inp, "AXChildren") or () if (f := frame(k))), r)
    inset = (max(0, c[0] - r[0]), max(0, c[1] - r[1]), max(0, r[2] - c[2]), max(0, r[3] - c[3]))
    size = round(min(30, c[3] - c[1]) / FONT_OF_LINE)
    return inset, (".AppleSystemUIFont", float(max(12, min(17, size))))


def select_part(inp, find: str) -> bool:
    """Selects `find` in the field; True only if the selection then really is that text."""
    i = str(attr(inp, "AXValue") or "").find(find)
    if i < 0:
        return False
    rng = AXValueCreate(kAXValueCFRangeType, (i, len(find)))
    if AXUIElementSetAttributeValue(inp, "AXSelectedTextRange", rng) != 0:
        return False
    time.sleep(0.1)
    return str(attr(inp, "AXSelectedText") or "").replace("\xa0", " ") == find


def has_chip(inp) -> bool:
    level, left = [inp], 200
    while level and left > 0:
        below = []
        for el in level:
            for c in attr(el, "AXChildren") or ():
                left -= 1
                if fieldreader._CHIP.search(classes(c)) or attr(c, "AXRole") in ("AXImage", "AXButton"):
                    return True
                below.append(c)
        level = below
    return False


def _label(el) -> str:
    return str(attr(el, "AXDescription") or attr(el, "AXTitle") or "")


def read_conversation(inp, target: Target) -> tuple[str, bool] | None:
    """The end of the conversation, and whether the answer is still being written."""
    box, scope = box_of(inp, target), inp
    for _ in range(16):
        scope = attr(scope, "AXParent")
        if scope is None:
            return None
        if any(c.startswith(target.conv_class) for c in classes(scope).split()):
            break
    else:
        return None
    texts: list[str] = []
    left, chars, busy = CONV_NODES, 0, False

    def visit(el) -> bool:                      # False: enough
        nonlocal left, chars, busy
        for c in reversed(attr(el, "AXChildren") or ()):
            left -= 1
            if left <= 0 or chars >= nextprompt.TAIL_CHARS:
                return False
            if box is not None and c == box:
                continue
            role = attr(c, "AXRole")
            if role == "AXStaticText":
                if text := str(attr(c, "AXValue") or "").strip():
                    texts.append(text)
                    chars += len(text) + 1
            elif role == "AXButton":
                busy = busy or _label(c) in target.busy_names
            elif not visit(c):
                return False
        return True
    visit(scope)
    level = [box] if box is not None else []    # the stop button sits in the input box
    for _ in range(6):
        level = [c for el in level for c in attr(el, "AXChildren") or ()]
        busy = busy or any(_label(c) in target.busy_names for c in level)
    tail = "\n".join(reversed(texts))[-nextprompt.TAIL_CHARS:]
    return (tail, busy) if tail else None


class ClaudeTracker(QThread):
    """The same signals and methods as tracker.ClaudeTracker."""

    changed = Signal(object)
    delivered = Signal(bool, str)
    conversation = Signal(str, str, bool)
    field = Signal(str, str)
    replaced = Signal(bool, str, object)
    focused = Signal(str, str)

    def __init__(self, own_pid: int, debug: bool = False):
        super().__init__()
        self._own_pid, self._debug = own_pid, debug
        self._running = True
        self._jobs: queue.Queue = queue.Queue()
        self._reading = self._fielding = self._covering = False
        self._force_measure = False
        self._last_field: tuple[str, str] | None = None
        self._metrics: dict[str, tuple] = {}

    def set_reading(self, on: bool) -> None:
        self._reading = on

    def set_field_reading(self, on: bool) -> None:
        self._last_field = None
        self._fielding = on

    def set_covering(self, on: bool) -> None:
        self._covering = on
        self._force_measure = True

    def remeasure(self) -> None:
        self._force_measure = True

    def replace(self, job: fieldreader.Replace) -> None:
        self._jobs.put(job)

    def pass_key(self, job: PassKey) -> None:
        self._jobs.put(job)

    def deliver(self, text: str, send: bool) -> None:
        self._jobs.put((text, send))

    def stop(self) -> None:
        self._running = False
        self.wait(4000)

    # -- changing the field -------------------------------------------------------
    @staticmethod
    def _only_copy(text: str) -> tuple[bool, str, None]:
        clipboard_set_text(text)
        return False, tr("t_field_copied"), None

    @staticmethod
    def _focus(pid: int, inp) -> bool:
        activate_pid(pid)
        end = time.monotonic() + 1.0
        while front_pid() != pid and time.monotonic() < end:
            time.sleep(0.02)
        AXUIElementSetAttributeValue(inp, "AXFocused", True)
        time.sleep(0.15)
        return front_pid() == pid

    def _paste(self, pid: int, inp, text: str, place, send: bool) -> tuple[bool, str]:
        if inp is None:
            return False, tr("t_no_input")
        backup = clipboard_get_text()
        try:
            clipboard_set_text(text)
            if not self._focus(pid, inp):
                return False, tr("t_no_focus")
            if stop := place():
                return False, stop
            key_combo(VK_CONTROL, VK_V)
            time.sleep(0.4)
            if send:
                key_combo(VK_RETURN)
                time.sleep(0.3)
            return True, tr("t_sent") if send else tr("t_pasted")
        except Exception as exc:
            return False, tr("t_error", err=exc)
        finally:
            if backup is not None:
                clipboard_set_text(backup)

    def _deliver(self, pid: int, inp, text: str, send: bool) -> tuple[bool, str]:
        def place() -> str:
            key_combo(VK_CONTROL, VK_A)
            time.sleep(0.05)
            return ""
        return self._paste(pid, inp, text, place, send)

    def _replace(self, pid: int, inp, name: str, job: fieldreader.Replace) -> tuple[bool, str, str | None]:
        """As on Windows: the field is read again first, and a changed text is left alone."""
        if inp is None:
            return False, tr("t_no_input"), None
        if read_field(inp, name) != job.expected:
            return False, tr("t_field_changed"), None
        if job.op == "all" and job.expected and has_chip(inp):
            return self._only_copy(job.text)
        copy = False

        def place() -> str:
            nonlocal copy
            if read_field(inp, name) != job.expected:
                return tr("t_field_changed")
            if job.op == "replace":
                copy = not select_part(inp, job.find)
                return tr("t_field_copied") if copy else ""
            key_combo(VK_CONTROL, {"append": VK_END, "prepend": VK_HOME}.get(job.op, VK_A))
            time.sleep(0.05)
            return ""
        ok, msg = self._paste(pid, inp, job.text, place, False)
        if copy:
            return self._only_copy(job.text)
        return ok, msg, read_field(inp, name) if ok else None

    # -- main loop ------------------------------------------------------------------
    @staticmethod
    def _open_app(pid: int, new: bool):
        """The app's accessibility element. The web page's part exists only on request."""
        app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, 1.5)
        if new and AXUIElementSetAttributeValue(app, "AXManualAccessibility", True) != 0:
            AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True)
        return app

    def run(self) -> None:
        backoff, enabled = Backoff(), set()
        pid = hwnd = streak = front = 0
        app = win = inp = box = target = rect = measured = text_rect = None
        last_measure = last_field = last_focus = last_find = last_title = next_conv = 0.0
        last_state, title = State(), ""
        while self._running:
            now = time.time()
            try:
                if not trusted():
                    time.sleep(0.5)
                    continue
                front = front_pid()
                if front and front != self._own_pid and (front != pid or now - last_title > 0.5):
                    last_title = now
                    name = _name(front)
                    if name in APPS:
                        a = self._open_app(front, front not in enabled)
                        enabled.add(front)
                        w = attr(a, "AXFocusedWindow") or attr(a, "AXMainWindow")
                        h = front_window(front)
                        new = str(attr(w, "AXTitle") or "") if w is not None else ""
                        t = target_for(name, new)
                        if t is not None and h and (front != pid or h != hwnd or t is not target):
                            pid, app, win, hwnd, target = front, a, w, h, t
                            inp = box = rect = measured = text_rect = None
                            backoff.foreground(hwnd, now)
                        elif new != title and hwnd:
                            backoff.foreground(hwnd, now)
                        title = new
                if app is not None and now - last_focus > FOCUS_POLL_S and front == pid:
                    last_focus = now
                    f = attr(app, "AXFocusedUIElement")
                    if f is not None and is_input(f, target):
                        if self._covering:
                            self.focused.emit(f"{target.name}:{hwnd}", read_field(f, target.name) or "")
                        if inp is None or f != inp:
                            inp, box = f, box_of(f, target)
                            backoff.succeeded(hwnd)
                            self._force_measure = True
                if win is not None and inp is None and backoff.due(hwnd, now) and now - last_find > 0.5:
                    last_find = now
                    t0 = time.perf_counter()
                    inp = find_input(win, target)
                    if self._debug:
                        print(f"[find] {target.name}: {time.perf_counter() - t0:.2f}s found={inp is not None}",
                              flush=True)
                    if inp is None:
                        backoff.failed(hwnd, now)
                    else:
                        box = box_of(inp, target)
                        backoff.succeeded(hwnd)
                        self._force_measure = True
                if inp is not None and (self._force_measure or now - last_measure > MEASURE_S):
                    last_measure, self._force_measure = now, False
                    r = frame(inp)
                    rect = r and (frame(box) if box is not None else
                                  (r[0] - 16, r[1] - 12, r[2] + 8, r[3] + 48))
                    if rect is None:
                        inp = box = None
                    else:
                        measured = window_rect(hwnd)
                        if self._covering:
                            if read_field(inp, target.name) == "" and (m := metrics(inp)):
                                self._metrics[target.name] = m
                            if target.name in self._metrics:
                                i = self._metrics[target.name][0]
                                text_rect = (r[0] + i[0], r[1] + i[1], r[2] - i[2], r[3] - i[3])
                near = front == pid or (self._covering and front == self._own_pid)
                if self._reading and inp is not None and near and now >= next_conv:
                    t0 = time.time()
                    res = read_conversation(inp, target)
                    next_conv = time.time() + max(1.0, 4 * (time.time() - t0))
                    if res is not None:
                        self.conversation.emit(f"{target.name}:{hwnd}", *res)
                if self._fielding and inp is not None and near and now - last_field > FIELD_POLL_S:
                    last_field = now
                    text = read_field(inp, target.name)
                    got = (f"{target.name}:{hwnd}", text)
                    if text is not None and got != self._last_field:
                        self._last_field = got
                        self.field.emit(*got)
                streak = 0
            except Exception as exc:
                if self._debug:
                    print("tracker:", type(exc).__name__, exc, flush=True)
                inp = box = rect = None
                streak += 1
                if streak >= ERROR_LIMIT:
                    app = win = target = None
                    pid = hwnd = streak = 0
            ok = rect is not None and measured is not None and front in (pid, self._own_pid)
            name = target.name if target else ""
            state = State(visible=ok, hwnd=hwnd, pid=pid, input=rect if ok else None,
                          measured_win=measured if ok else None, target=name,
                          text=text_rect if ok and self._covering else None,
                          font=self._metrics[name][1] if self._covering and name in self._metrics else None)
            if state != last_state:
                last_state = state
                self.changed.emit(state)
            try:
                job = self._jobs.get(timeout=POLL_S)
            except queue.Empty:
                continue
            if isinstance(job, PassKey):
                if inp is not None and self._focus(pid, inp):
                    type_char(job.char) if job.char else key_combo(*job.vks)
            elif isinstance(job, fieldreader.Replace):
                done, msg, after = self._replace(pid, inp, name, job)
                if after is not None:
                    self._last_field = (f"{name}:{hwnd}", after)
                self.replaced.emit(done, msg, after)
            else:
                self.delivered.emit(*self._deliver(pid, inp, *job))


class WindowWatcher:
    """The counterpart of winevents.WindowWatcher: looks at the followed window's place on a timer."""

    def __init__(self, on_move, on_move_end) -> None:
        self._on_move, self._on_move_end = on_move, on_move_end
        self._hwnd, self._rect, self._still = 0, None, 99
        self._timer = QTimer()
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._look)

    def watch(self, pid: int, hwnd: int) -> None:
        if hwnd != self._hwnd:
            self._hwnd, self._rect, self._still = hwnd, window_rect(hwnd), 99
        if pid and hwnd:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def unwatch(self) -> None:
        self._timer.stop()
        self._hwnd = 0

    def _look(self) -> None:
        r = window_rect(self._hwnd)
        if r != self._rect:
            self._rect, self._still = r, 0
            self._on_move()
        elif self._still < 5:
            self._still += 1
            if self._still == 5:
                self._on_move_end()
