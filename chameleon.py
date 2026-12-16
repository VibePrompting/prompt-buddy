"""The "Chameleon" appearance: our text box lies on the chat app's own one and looks like it.

`CoverWindow` holds the panel's editor. Empty, it is clear, so the app's placeholder shows through; with
text it is filled with the box's own colour. Longer text grows upwards and the grown part draws the box's
border. `look_of` finds that colour from the pixels of the box beside the cover.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QPlainTextEdit, QWidget

EVEN_SHARE = 0.5        # at least this share of the box must be one colour
MIN_SAMPLES = 120
_NEAR = 3               # colours this close (per channel) count as the same
RADIUS = 10             # the box's rounded corners in the grown part
EDGE = 2                # the fill goes this far around the text line


@dataclass(frozen=True)
class Look:
    """What the app's input box looks like."""
    fill: tuple[int, int, int]
    border: tuple[int, int, int]

    @property
    def dark(self) -> bool:
        r, g, b = self.fill
        return 0.299 * r + 0.587 * g + 0.114 * b < 128


def _near(a: tuple[int, int, int], b: tuple[int, int, int]) -> bool:
    return all(abs(x - y) <= _NEAR for x, y in zip(a, b))


def look_of(pixels: bytes, w: int, h: int, skip: list[QRect]) -> Look | None:
    """The box's look from its pixels (BGRX rows). `skip`: the parts our own windows cover, in the same
    coordinates. None if too little is visible or no colour covers enough of it."""
    def at(x: int, y: int) -> tuple[int, int, int]:
        i = (y * w + x) * 4
        return pixels[i + 2], pixels[i + 1], pixels[i]
    step = max(1, int((w * h / 6000) ** 0.5))
    seen = Counter(at(x, y) for y in range(step, h - step, step) for x in range(step, w - step, step)
                   if not any(r.contains(x, y) for r in skip))
    total = sum(seen.values())
    if total < MIN_SAMPLES:
        return None
    fill = seen.most_common(1)[0][0]
    if sum(n for c, n in seen.items() if _near(c, fill)) < EVEN_SHARE * total:
        return None
    ys = [y for y in range(h // 4, 3 * h // 4) if not any(r.contains(0, y) for r in skip)]
    edge = next((c for x in (0, 1) for c, _n in Counter(at(x, y) for y in ys).most_common(1)
                 if not _near(c, fill)), fill)
    return Look(fill, edge)


class CoverWindow(QWidget):
    """The editor's window. All rects are global, in logical px."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Prompt Buddy")
        self.edit: QPlainTextEdit | None = None
        self.look: Look | None = None
        self._extra = 0
        self._last: tuple | None = None

    # -- the editor -------------------------------------------------------------
    def take(self, edit: QPlainTextEdit) -> None:
        self.edit = edit
        edit.setParent(self)
        edit.document().setDocumentMargin(0)
        edit.show()
        self._last = None

    def set_look(self, look: Look, selection: str, selection_text: str) -> None:
        self.look = look
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: transparent; border: none; padding: 0;"
            f" color: {'#ececec' if look.dark else '#1a1a1a'};"
            f" selection-background-color: {selection}; selection-color: {selection_text}; }}")
        self.update()

    # -- place ------------------------------------------------------------------
    def grown(self) -> int:
        """How far it reaches above the app's box."""
        return self._extra

    def place(self, text: QRectF, box: QRectF, font: tuple[str, float]) -> None:
        """`text`: the app's first text line; `box`: its whole input box."""
        edit = self.edit
        f = QFont(font[0])
        f.setPointSizeF(font[1])
        if edit.font().family() != f.family() or edit.font().pointSizeF() != f.pointSizeF():
            edit.setFont(f)
        if edit.width() != round(text.width()):
            edit.setFixedWidth(round(text.width()))       # the wrapped lines change: its height follows
        line, high = edit.fontMetrics().lineSpacing(), edit.height()
        bottom = round(text.top() + (text.height() + line) / 2) + 1      # under the app's own first line
        one = high <= line + 4
        # the room above the text line inside the box is free for the second line's start
        self._extra = 0 if one else max(0, high - line - 2)
        if one:
            win = text.adjusted(-EDGE, -EDGE, EDGE, EDGE).toAlignedRect().united(
                QRect(round(text.left()), bottom - high, 1, high))
        else:
            top = round(box.top()) - self._extra
            win = QRect(round(box.left()), top, round(box.width()),
                        max(bottom, round(text.bottom()) + EDGE) - top)
        key = (win.getRect(), bottom, high, round(text.left()))
        if key != self._last:
            self._last = key
            self.setGeometry(win)
            if one:
                self.clearMask()
            else:                               # beside the text line the app may have buttons: they stay free
                row = round(text.top()) - EDGE - win.top()
                self.setMask(QRegion(0, 0, win.width(), row).united(QRegion(
                    round(text.left()) - EDGE - win.left(), row, round(text.width()) + 2 * EDGE, win.height() - row)))
            edit.move(round(text.left()) - win.left(), bottom - high - win.top())
            self.update()

    def rects(self) -> list[QRect]:
        return [self.geometry()] if self.isVisible() else []

    # -- painting ---------------------------------------------------------------
    def filled(self) -> bool:
        return self.edit is not None and not self.edit.document().isEmpty()

    def paintEvent(self, _event) -> None:
        if self.look is None:
            return
        p = QPainter(self)
        fill = QColor(*self.look.fill)
        if not self.filled():
            fill.setAlpha(1)                    # invisible, but a click still lands here
            p.fillRect(self.rect(), fill)
            return
        if not self._extra:
            p.fillRect(self.rect(), fill)
            return
        # the top of a taller box: it runs on below, so the bottom edge is left open
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, 2 * RADIUS), RADIUS, RADIUS)
        p.fillPath(path, fill)
        p.setPen(QPen(QColor(*self.look.border), 1))
        p.drawPath(path)

    def closeEvent(self, event) -> None:
        event.ignore()                          # Alt+F4 must not take the text box away
