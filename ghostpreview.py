"""The Settings preview of the ghost: a small input box with the ghost doing what the chosen
settings say, and the try buttons' moves (with the score colour they would bring)."""

from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

import ghost
import theme
from winutil import reduced_motion

HEIGHT = 132
BOX_H = 42
BOX_MARGIN = 18
THINK_MS = 2000
SCORE_SHOW_MS = 1500        # a try's score colour stays this long


class GhostPreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(200)
        self._settings = ghost.settings_of({})
        self._brain = ghost.Brain(self._motion(), self._settings["corner"])
        self._state = "own"
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._think_off = QTimer(self, singleShot=True)
        self._think_off.timeout.connect(lambda: self._brain.set_thinking(False))
        self._state_off = QTimer(self, singleShot=True)
        self._state_off.timeout.connect(self._own_again)
        self._size()

    def _motion(self) -> str:
        return "off" if reduced_motion() else self._settings["motion"]

    def _size(self) -> None:
        self._w = ghost.SIZES[self._settings["size"]]
        self._h = self._w / ghost.COLS * ghost.ROWS

    def set_settings(self, settings: dict) -> None:
        """The choices shown on the Ghost page (ghost.settings_of form)."""
        self._settings = dict(settings)
        self._brain.configure(self._motion(), self._settings["corner"])
        self._brain.x = None
        self._size()
        if not self._settings["score_color"]:
            self._state = "own"
        self.update()

    def play(self, name: str) -> None:
        """A try button: "hop", "flip", "freak", "think" or "walk"."""
        now = float(self._clock.elapsed())
        if name == "think":
            self._brain.set_thinking(True)
            self._think_off.start(THINK_MS)
        else:
            self._brain.react(name, now)
            if self._brain.action is None and name in ghost.DURATION_MS:
                self._brain.action = name          # motion off: still show what the move is
                self._brain._start = now
        if name in ("freak", "hop", "flip") and self._settings["score_color"]:
            self._state = "low" if name == "freak" else "high"
            self._state_off.start(SCORE_SHOW_MS)
        self.update()

    def _own_again(self) -> None:
        self._state = "own"
        self.update()

    def _box(self) -> QRectF:
        return QRectF(BOX_MARGIN, self.height() - 16 - BOX_H, self.width() - 2 * BOX_MARGIN, BOX_H)

    def _tick(self) -> None:
        box = self._box()
        self._brain.tick(float(self._clock.elapsed()), box.width(), self._w, False)
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._timer.start(33)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1c1c1e"))
        p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        box = self._box()
        p.setBrush(QColor("#2a2a2d"))
        p.setPen(QColor("#3a3a3f"))
        p.drawRoundedRect(box, 16, 16)
        if self._brain.x is None:
            self._brain.tick(float(self._clock.elapsed()), box.width(), self._w, False)
        colors = ghost.colors_for(self._settings["color"], self._state, theme.current())
        cell = self._w / ghost.COLS
        gx = box.left() + self._brain.x
        gy = box.top() + cell - self._h
        ghost.paint_ghost_window(p, self._brain, colors, gx, gy, self._w, self._h,
                                 float(self._clock.elapsed()), self._motion())
