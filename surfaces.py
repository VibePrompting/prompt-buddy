"""What the trackers of every system share: the supported chat surfaces, the measured state of their input
box and the search back-off. `tracker.py` follows them on Windows, `mac_tracker.py` on macOS."""

from __future__ import annotations

from dataclasses import dataclass, replace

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
