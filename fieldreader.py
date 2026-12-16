"""Reading the chat app's own input field, and selecting a part of it (UI Automation).

Used by the "Ghost only" appearance, where the user types into the app's field and Prompt Buddy
has no text box of its own, and by "Chameleon", whose cover needs the field's font and text area.
Runs on the tracker's thread.

Measured on 2026-12-15: a read takes 1–3 ms; an empty ProseMirror field (Claude desktop, ChatGPT)
reads as a single line break, and its blank lines are missing from the text, so a fix replaces only
its own part of the field, never the whole text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Claude Code shows its placeholder as the field's text (extension 2.1.346); it must not be scored
_PLACEHOLDERS = {
    "Claude Code (VS Code)": re.compile(
        r"Queue another message…|Listening…|Ask Claude|Ask Claude to edit…"
        r"|\S+(?: \S+)? to (?:mention selection|attach selected text|focus or unfocus Claude)"
        r"|(?:Or d|D)escribe something to build, change, or fix"),
}
_CHIP = re.compile(r"mention|chip|pill|attachment", re.I)
_MAX_NODES = 400


@dataclass(frozen=True)
class Replace:
    """A change to make in the field. `expected`: the text it was made for; if the field holds
    something else by now, the change is dropped. op: all | replace (`find` → `text`) | append | prepend."""
    expected: str
    op: str
    text: str
    find: str = ""


def clean(raw: str, target_name: str) -> str:
    """The user's text: no trailing line breaks, no placeholder, ordinary spaces."""
    text = raw.replace("\r\n", "\n").replace("\xa0", " ").rstrip("\n")
    ph = _PLACEHOLDERS.get(target_name)
    return "" if ph and ph.fullmatch(text.strip()) else text


def read(inp, target_name: str) -> str | None:
    """The field's text; None if it cannot be read right now."""
    try:
        return clean(inp.GetValuePattern().Value or "", target_name)
    except Exception:
        return None


def _nodes(el, left: list[int]):
    for c in el.GetChildren():
        if left[0] <= 0:
            return
        left[0] -= 1
        yield c
        yield from _nodes(c, left)


def select_part(inp, find: str) -> bool:
    """Selects `find` in the field. Chromium's search can return a shifted range when the text has
    several paragraphs, so the selection counts only if its text is exactly `find`; otherwise each
    text piece is searched on its own."""
    def attempt(pattern, rng) -> bool:
        hit = rng.FindText(find, False, False) if rng is not None else None
        if hit is None:
            return False
        hit.Select(waitTime=0.05)
        sel = pattern.GetSelection()
        return len(sel) == 1 and sel[0].GetText(-1).replace("\xa0", " ") == find
    try:
        tp = inp.GetTextPattern()
        if attempt(tp, tp.DocumentRange):
            return True
        return any(c.ControlTypeName == "TextControl" and attempt(tp, tp.RangeFromChild(c))
                   for c in _nodes(inp, [_MAX_NODES]))
    except Exception:
        return False


def has_chip(inp) -> bool:
    """Whether the field seems to hold something that is not plain text (a mention, a file chip):
    replacing the whole text would destroy it. Only as good as the app's class names."""
    try:
        return any(_CHIP.search(c.ClassName or "") or c.ControlTypeName in ("ImageControl", "ButtonControl")
                   for c in _nodes(inp, [_MAX_NODES]))
    except Exception:
        return False


_FONT_NAME, _FONT_SIZE = 40005, 40006        # UIA text attribute ids
_DEFAULT_FONT = ("Segoe UI", 11.0)


def metrics(inp) -> tuple[tuple[int, int, int, int], tuple[str, float]] | None:
    """Of an EMPTY field: how far its first line is from the field's left, top, right and bottom edge
    (physical px), and its font (family, points). None if it cannot be read right now."""
    try:
        r = inp.BoundingRectangle
        c = next((c.BoundingRectangle for c in inp.GetChildren()
                  if c.BoundingRectangle.bottom > c.BoundingRectangle.top), r)
        rng = inp.GetTextPattern().DocumentRange.textRange
        name, size = rng.GetAttributeValue(_FONT_NAME), rng.GetAttributeValue(_FONT_SIZE)
        font = (name if isinstance(name, str) and name else _DEFAULT_FONT[0],
                float(size) if isinstance(size, (int, float)) and size > 0 else _DEFAULT_FONT[1])
        inset = tuple(max(0, v) for v in (c.left - r.left, c.top - r.top, r.right - c.right, r.bottom - c.bottom))
        return inset, font
    except Exception:
        return None
