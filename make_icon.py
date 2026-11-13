"""Az app ikonja (prompt_buddy.ico) a szellem-rajzból, több méretben. Egyszer kell futtatni."""

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

from glass import paint_ghost

app = QGuiApplication(sys.argv)
img = QImage(256, 256, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
paint_ghost(p, QRectF(-56, -56, 368, 368), True, 0, 0)   # nagyobb szellem, kevesebb fény
p.end()
out = Path(__file__).with_name("prompt_buddy.ico")
print("mentve:" if img.save(str(out), "ICO") else "HIBA:", out)
