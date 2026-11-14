"""The app icon (prompt_buddy.ico) from the ghost drawing, in several sizes. Run it once."""

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

from glass import paint_ghost

app = QGuiApplication(sys.argv)
img = QImage(256, 256, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
paint_ghost(p, QRectF(-56, -56, 368, 368), True, 0, 0)   # bigger ghost, less glow
p.end()
out = Path(__file__).with_name("prompt_buddy.ico")
print("mentve:" if img.save(str(out), "ICO") else "HIBA:", out)
