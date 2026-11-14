"""The score display: a big number and per-dimension bars, with a count-up animation."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

import theme
from winutil import reduced_motion

HEIGHT = 66
NUMBER_W = 84
ANIM_MS = 650


def value_color(th: dict, v: float) -> str:
    return th["red"] if v < 40 else th["amber"] if v < 70 else th["green"]


class ScoreView(QWidget):
    level_changed = Signal(float)   # glow strength (0–1) from the displayed score
    improved = Signal()             # the score went up compared with the previous one
    shown_changed = Signal(int)     # the number shown during the animation; -1 = no score

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._rows: list[tuple[str, int | None, int | None]] = []
        self._before: int | None = None
        self._target: int | None = None
        self._shown = 0.0
        self._from = 0.0
        self._fills: list[float] = []
        self._fills_from: list[float] = []
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(ANIM_MS)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._step)

    @staticmethod
    def _value(row: tuple[str, int | None, int | None]) -> int:
        return row[2] if row[2] is not None else row[1]

    def show_scores(self, rows: list[tuple[str, int | None, int | None]],
                    before: int | None, after: int | None) -> None:
        """rows: (name, before, after); after is None if there is no comparison."""
        target = after if after is not None else before
        values = [self._value(r) for r in rows]
        unchanged = target == self._target and values == [round(f) for f in self._fills]
        self._rows, self._before = rows, (before if after is not None else None)
        if unchanged:
            self.update()
            return
        old = self._target
        self._target = target
        self._from = self._shown
        self._fills_from = self._fills if len(self._fills) == len(values) else [0.0] * len(values)
        self._fills = list(self._fills_from)
        self._anim.stop()
        if reduced_motion():
            self._step(1.0)
        else:
            self._anim.start()
        if old is not None and target is not None and target > old:
            self.improved.emit()

    def clear(self) -> None:
        self._anim.stop()
        self._rows, self._before, self._target = [], None, None
        self._shown, self._from = 0.0, 0.0
        self._fills, self._fills_from = [], []
        self.level_changed.emit(0.0)
        self.shown_changed.emit(-1)
        self.hide()

    def _step(self, t: float) -> None:
        if self._target is None:
            return
        self._shown = self._from + (self._target - self._from) * t
        self._fills = [a + (self._value(r) - a) * t for a, r in zip(self._fills_from, self._rows)]
        self.level_changed.emit(theme.level_of(self._shown))
        self.shown_changed.emit(round(self._shown))
        self.update()

    def paintEvent(self, _event) -> None:
        if self._target is None:
            return
        th = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_number(p, th)
        self._paint_rows(p, th)

    def _paint_number(self, p: QPainter, th: dict) -> None:
        font = QFont()
        font.setFamilies(list(th["big_font"]))
        font.setPixelSize(th["big_px"])
        font.setWeight(QFont.Weight(th["big_weight"]))
        p.setFont(font)
        p.setPen(QColor(th["score_num"] or value_color(th, self._shown)))
        small = self._before is not None
        box = QRectF(0, 0, NUMBER_W, HEIGHT - 16 if small else HEIGHT)
        p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, str(round(self._shown)))
        if small:
            delta = self._target - self._before
            note = QFont(self.font())
            note.setPixelSize(11)
            p.setFont(note)
            p.setPen(QColor(th["green"]) if delta > 0 else _soft(th))
            p.drawText(QRectF(0, HEIGHT - 16, NUMBER_W, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{self._before} → {self._target} ({delta:+d})")

    def _paint_rows(self, p: QPainter, th: dict) -> None:
        if not self._rows:
            return
        font = QFont(self.font())
        font.setPixelSize(11)
        p.setFont(font)
        fm = QFontMetrics(font)
        left = NUMBER_W + 8
        avail = self.width() - left
        cols = 2 if avail >= 300 else 1
        per_col = (len(self._rows) + cols - 1) // cols
        row_h = 15
        top = (HEIGHT - per_col * row_h) / 2
        col_w = (avail - (cols - 1) * 14) / cols
        label_w = max(fm.horizontalAdvance(r[0]) for r in self._rows) + 8
        for i, row in enumerate(self._rows):
            col, line = i // per_col, i % per_col
            x = left + col * (col_w + 14)
            y = top + line * row_h
            value = self._value(row)
            num = f"{row[1]}→{row[2]}" if row[1] is not None and row[2] is not None else str(value)
            num_w = fm.horizontalAdvance("100→100") if self._before is not None \
                else fm.horizontalAdvance("100")
            p.setPen(_soft(th))
            p.drawText(QRectF(x, y, label_w, row_h), Qt.AlignLeft | Qt.AlignVCenter, row[0])
            p.drawText(QRectF(x + col_w - num_w, y, num_w, row_h), Qt.AlignRight | Qt.AlignVCenter, num)
            bar = QRectF(x + label_w, y + row_h / 2 - 2.5, max(col_w - label_w - num_w - 6, 8), 5)
            self._paint_bar(p, th, bar, self._fills[i] if i < len(self._fills) else value, value)

    @staticmethod
    def _paint_bar(p: QPainter, th: dict, bar: QRectF, fill: float, value: int) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(*th["bar_track"]))
        p.drawRoundedRect(bar, 2.5, 2.5)
        part = QRectF(bar.left(), bar.top(), bar.width() * max(0.0, min(fill, 100.0)) / 100, bar.height())
        if th["bar_fill"]:
            grad = QLinearGradient(bar.topLeft(), bar.topRight())
            grad.setColorAt(0, QColor(th["bar_fill"][0]))
            grad.setColorAt(1, QColor(th["bar_fill"][1]))
            p.setBrush(grad)
        else:
            p.setBrush(QColor(value_color(th, value)))
        p.drawRoundedRect(part, 2.5, 2.5)


def _soft(th: dict) -> QColor:
    """QColor does not understand QSS's rgba(r, g, b, a) text: QPainter needs a colour made from it."""
    text = th["soft"]
    if text.startswith("rgba("):
        r, g, b, a = (int(x) for x in text[5:-1].split(","))
        return QColor(r, g, b, a)
    return QColor(text)
