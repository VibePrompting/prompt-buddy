"""The suggestions as a list (the "Ghost only" appearance, where nothing can be highlighted in the text)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class FixList(QWidget):
    """One row per suggestion: the change, accept, reject."""

    accepted = Signal(int)
    rejected = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(6)
        self.rows: list[tuple[QLabel, QPushButton, QPushButton]] = []

    def set_rows(self, rows: list[tuple[str, str]], accept_tip: str, reject_tip: str) -> None:
        """rows: (the change as rich text, the reason for the tooltip)."""
        while self._lay.count():
            w = self._lay.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.rows = []
        for i, (change, reason) in enumerate(rows):
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            text = QLabel(change, objectName="q")
            text.setTextFormat(Qt.RichText)
            text.setWordWrap(True)
            text.setToolTip(reason)
            yes, no = QPushButton("✓", objectName="mini"), QPushButton("✕", objectName="mini")
            for b, tip, signal in ((yes, accept_tip, self.accepted), (no, reject_tip, self.rejected)):
                b.setToolTip(tip)
                b.setAccessibleName(tip)
                b.clicked.connect(lambda _c=False, i=i, signal=signal: signal.emit(i))
            h.addWidget(text, 1)
            h.addWidget(yes, 0, Qt.AlignTop)
            h.addWidget(no, 0, Qt.AlignTop)
            self._lay.addWidget(row)
            self.rows.append((text, yes, no))
