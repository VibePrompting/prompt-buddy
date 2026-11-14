"""The guided card's parts: score in the header, step bar and the ghost's bubble."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from flowlayout import FlowLayout
from i18n import t

SPEECH_TAIL = 6       # the bubble's tail sticks out this much beyond the body's left edge


def _repolish(*widgets: QWidget) -> None:
    """The QSS property selector ([ready="true"]) only applies after re-polishing."""
    for w in widgets:
        w.style().unpolish(w)
        w.style().polish(w)


class _Clickable(QFrame):
    clicked = Signal()

    def __init__(self, object_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent, objectName=object_name)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class ScoreChip(_Clickable):
    """"Score 41" in the header; a click opens the per-dimension bars."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("score", parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(6)
        self.label = QLabel(objectName="scoreLabel")
        self.number = QLabel("–", objectName="scoreNum")
        lay.addWidget(self.label, 0, Qt.AlignVCenter)
        lay.addWidget(self.number, 0, Qt.AlignVCenter)

    def retranslate(self) -> None:
        self.label.setText(t("g_score"))

    def set_value(self, value: int) -> None:
        """value < 0: no score yet."""
        self.number.setText(str(value) if value >= 0 else "–")

    def set_busy(self, busy: bool) -> None:
        if self.number.property("busy") != busy:
            self.number.setProperty("busy", busy)
            _repolish(self.number)


class Pill(_Clickable):
    """The step's main button: what it does, and which key does the same."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("pill", parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 8, 6)
        lay.setSpacing(8)
        self.text = QLabel(objectName="pillText", wordWrap=True)
        self.text.setTextFormat(Qt.PlainText)
        self.key = QLabel(objectName="key")
        lay.addWidget(self.text, 1)
        lay.addWidget(self.key, 0, Qt.AlignVCenter)

    def set_step(self, text: str, key: str, ready: bool = False, tip: str = "",
                 max_text_w: int = 360) -> None:
        self.text.setText(text)
        # the wrapping label would narrow itself: keep it on one line while it fits
        self.text.setMinimumWidth(min(self.text.fontMetrics().horizontalAdvance(text) + 4, max_text_w))
        self.key.setText(key)
        self.setToolTip(tip)
        self.setAccessibleName(f"{text} ({key})")
        if self.property("ready") != ready:
            for w in (self, self.text, self.key):
                w.setProperty("ready", ready)
            _repolish(self, self.text, self.key)


class GuideBar(QWidget):
    """One step at a time. The buttons do not take focus from the text, so Tab stays there."""

    accepted = Signal()
    rejected = Signal()
    picked = Signal(int)
    typed = Signal(str)     # own answer (Enter)
    finished = Signal()     # multiple-choice question: Done

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.max_text_w = 360     # fitted to the panel's width (_render_guide)
        lay = self.lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        self.row = QWidget()
        row = QHBoxLayout(self.row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.pill = Pill()
        self.pill.clicked.connect(self.accepted)
        self.close_btn = QPushButton("✕", objectName="pillX", focusPolicy=Qt.NoFocus)
        self.close_btn.clicked.connect(self.rejected)
        row.addWidget(self.pill, 0)
        row.addWidget(self.close_btn, 0, Qt.AlignTop)
        row.addStretch(1)
        lay.addWidget(self.row)

        self.q_head = QWidget()
        qh = QHBoxLayout(self.q_head)
        qh.setContentsMargins(0, 0, 0, 0)
        qh.setSpacing(6)
        self.question = QLabel(objectName="q", wordWrap=True)
        self.question.setTextFormat(Qt.PlainText)
        self.q_close = QPushButton("✕", objectName="questionX", focusPolicy=Qt.NoFocus)
        self.q_close.clicked.connect(self.rejected)
        qh.addWidget(self.question, 1)
        qh.addWidget(self.q_close, 0, Qt.AlignTop)
        lay.addWidget(self.q_head)
        self.chips: QWidget | None = None
        self._chips_key: tuple | None = None
        self.own = QLineEdit()
        self.own.returnPressed.connect(self._own_entered)
        lay.addWidget(self.own)

        self.note = QLabel(objectName="hint", wordWrap=True)
        lay.addWidget(self.note)
        lay.addStretch(1)     # the reserved height must not be filled by the button
        self.clear()

    def retranslate(self) -> None:
        self.close_btn.setToolTip(t("reject_tip"))
        self.q_close.setToolTip(t("skip_tip"))
        self.own.setPlaceholderText(t("own_ph"))

    def _only(self, *visible: QWidget) -> None:
        for w in (self.row, self.q_head, self.own, self.note):
            w.setVisible(w in visible)
        if self.chips is not None and self.q_head not in visible:
            self.chips.hide()
            self._chips_key = None

    def clear(self) -> None:
        self._only()

    def set_note_on_fill(self, on_fill: bool) -> None:
        """In the bubble the note sits on the dark button colour: it needs light text and its own indent."""
        self.note.setContentsMargins(*((10, 0, 8, 3) if on_fill else (0, 0, 0, 0)))
        if self.note.property("onFill") != on_fill:
            self.note.setProperty("onFill", on_fill)
            _repolish(self.note)

    def show_pill(self, text: str, key: str, closable: bool, note: str = "", ready: bool = False,
                  tip: str = "") -> None:
        self.pill.set_step(text, key, ready, tip, self.max_text_w)
        self.close_btn.setVisible(closable)
        self.note.setText(note)
        self._only(*((self.row, self.note) if note else (self.row,)))

    def show_note(self, text: str) -> None:
        self.note.setText(text)
        self._only(self.note)

    def show_question(self, question: dict, draft: list[str]) -> None:
        self.question.setText(question["question"])
        self.question.setToolTip(t("why_ask", why=question["why"]) if question.get("why") else "")
        self._only(self.q_head, self.own)
        key = (question["question"], tuple(question["options"]), tuple(draft))
        if key != self._chips_key:
            if key[:2] != (self._chips_key or (None, None))[:2]:
                self.own.clear()
            self._chips_key = key
            self._build_chips(question, draft)
        self.chips.show()

    def _build_chips(self, question: dict, draft: list[str]) -> None:
        if self.chips is not None:
            self.chips.hide()
            self.chips.deleteLater()
        box = self.chips = QWidget()
        flow = FlowLayout(box, spacing=6)
        for i, option in enumerate(question["options"]):
            b = QPushButton(option, objectName="chip", focusPolicy=Qt.NoFocus, checkable=True)
            b.setChecked(option in draft)
            if i < 9:
                b.setToolTip(f"Alt+{i + 1}")
            b.clicked.connect(lambda _c=False, n=i: self.picked.emit(n))
            flow.addWidget(b)
        if question["multi"]:
            done = QPushButton(t("g_done"), objectName="chipDone", focusPolicy=Qt.NoFocus)
            done.setEnabled(bool(draft))
            done.clicked.connect(self.finished)
            flow.addWidget(done)
        self.lay.insertWidget(self.lay.indexOf(self.own), box)

    def _own_entered(self) -> None:
        text = self.own.text().strip()
        if text:
            self.own.clear()
            self.typed.emit(text)


class SpeechBubble(QFrame):
    """The ghost's bubble above the card; the body's and tail's colour follow the step."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fill = QColor("#ffffff")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(SPEECH_TAIL + 3, 3, 3, 3)

    def set_fill(self, color: str, padding: int = 3) -> None:
        self.lay.setContentsMargins(SPEECH_TAIL + padding, padding, padding, padding)
        if QColor(color) != self._fill:
            self._fill = QColor(color)
            self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._fill)
        body = QRectF(self.rect()).adjusted(SPEECH_TAIL, 0, 0, 0)
        shape = QPainterPath()
        shape.addRoundedRect(body, 12, 12)
        y = body.bottom() - 16
        tail = QPainterPath(QPointF(SPEECH_TAIL + 1, y - 6))
        tail.lineTo(0, y)
        tail.lineTo(SPEECH_TAIL + 1, y + 6)
        tail.closeSubpath()
        p.drawPath(shape.united(tail))
