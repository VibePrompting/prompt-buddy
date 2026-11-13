"""Üveg-látvány: izzó perem a Claude ablak körül, gömb-ikon, kártya és értesítés (toast)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPropertyAnimation, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (QBrush, QColor, QGuiApplication, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import (QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton,
                               QStyle, QStyleOption, QVBoxLayout, QWidget)

import theme
from winutil import reduced_motion

GLOW_PAD = 10      # a perem ennyivel lóg túl az ablakon
CARD_RADIUS = 16
SUN_CORE = (255, 243, 207)


def _overlay_flags(w: QWidget, click_through: bool) -> None:
    flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
             | Qt.WindowDoesNotAcceptFocus)
    if click_through:
        flags |= Qt.WindowTransparentForInput
    w.setWindowFlags(flags)
    w.setAttribute(Qt.WA_TranslucentBackground)
    w.setAttribute(Qt.WA_ShowWithoutActivating)


def glow_effect(blur: int, alpha: int) -> QGraphicsDropShadowEffect:
    e = QGraphicsDropShadowEffect()
    e.setBlurRadius(blur)
    e.setOffset(0, 0)
    e.setColor(QColor(*theme.current()["glow"], alpha))
    return e


class CardFrame(QWidget):
    """A panel kártyája: a QSS-háttér fölé a téma szerint a pontszámmal felkelő fényt festi."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._level = 0.0

    def set_level(self, level: float) -> None:
        if abs(level - self._level) >= 0.01 or (level == 0 and self._level != 0):
            self._level = level
            self.update()

    def paintEvent(self, _event) -> None:
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PE_Widget, opt, p, self)
        th = theme.current()
        if not th["sun_max"] and not th["sunline"]:
            return
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), CARD_RADIUS - 1, CARD_RADIUS - 1)
        p.setClipPath(shape)
        p.setPen(Qt.NoPen)
        if th["sun_max"]:
            self._paint_sun(p, th)
        if th["sunline"] and self._level > 0:
            line = QLinearGradient(0, 0, self.width(), 0)
            stops = th["sunline"]
            for i, color in enumerate(stops):
                line.setColorAt(i / (len(stops) - 1), QColor(color))
            p.setBrush(line)
            p.drawRect(QRectF(0, 0, self.width() * self._level, 3))

    def _paint_sun(self, p: QPainter, th: dict) -> None:
        w, h = self.width(), self.height()
        center = QRectF(self.rect()).center()
        center.setY(h + h * 0.15)
        radius = max(w, h) * 0.62 * (0.6 + 0.6 * self._level)
        if th["guided"]:           # irányított kártya: a nap a fejléc mögött kel, nem a szöveg alatt
            center.setY(th["guided"]["sun_y"])
            radius = th["guided"]["sun_r"] * (0.6 + 0.6 * self._level)
        alpha = (0.12 + 0.78 * self._level) * th["sun_max"]
        sun = QRadialGradient(center, radius)
        sun.setColorAt(0.0, QColor(*SUN_CORE, int(255 * alpha)))
        sun.setColorAt(0.45, QColor(*th["glow"], int(235 * alpha)))
        sun.setColorAt(1.0, QColor(*th["glow"], 0))
        p.setBrush(sun)
        p.drawRect(self.rect())


def fade_in(w: QWidget, ms: int = 260) -> None:
    w.setWindowOpacity(0.0)
    w.show()
    anim = QPropertyAnimation(w, b"windowOpacity", w)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.start(QPropertyAnimation.DeleteWhenStopped)


def glow_geometry(frame: QRectF, avail: QRectF) -> tuple[QRectF, bool]:
    """A perem-ablak helye és iránya (logikai pixel).

    frame: az ablak látható kerete; avail: a képernyő munkaterülete. Ha az ablak kitölti a
    munkaterületet (maximalizálva), kívül nincs hely: a perem a szél belső oldalára kerül
    (inside=True), különben a fény a képernyőn kívülre esne és nem látszana."""
    tol = 2.0
    inside = (frame.left() <= avail.left() + tol and frame.top() <= avail.top() + tol
              and frame.right() >= avail.right() - tol and frame.bottom() >= avail.bottom() - tol)
    if inside:
        return QRectF(frame), True
    return frame.adjusted(-GLOW_PAD, -GLOW_PAD, GLOW_PAD, GLOW_PAD), False


class EdgeGlow(QWidget):
    """Átkattintható izzó perem az ablak körül; csak a szélét festi, a tartalmat nem takarja."""

    def __init__(self) -> None:
        super().__init__()
        _overlay_flags(self, click_through=True)
        self._inside = False
        self._level = 0.0

    def set_level(self, level: float) -> None:
        """A pontszámmal erősödő fény; a klasszikus témánál (edge_min = 1) nem változik semmi."""
        if abs(level - self._level) >= 0.015 or (level == 0 and self._level != 0):
            self._level = level
            if theme.current()["edge_min"] < 1:
                self.update()

    def place(self, x: float, y: float, w: float, h: float, avail: QRectF | None = None) -> None:
        """x, y, w, h: az ablak LÁTHATÓ kerete; avail: a képernyő munkaterülete (ha megvan)."""
        frame = QRectF(x, y, w, h)
        geo, inside = glow_geometry(frame, avail) if avail is not None else \
            (frame.adjusted(-GLOW_PAD, -GLOW_PAD, GLOW_PAD, GLOW_PAD), False)
        if inside != self._inside:
            self._inside = inside
            self.update()
        self.setGeometry(geo.toRect())

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._inside:
            # maximalizált ablak: a perem a képernyő szélén belül, befelé halványul
            inner = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
            ring, radius = -1, 0          # a sávok befelé, szögletes sarok (maximalizálva)
        else:
            inner = QRectF(self.rect()).adjusted(GLOW_PAD, GLOW_PAD, -GLOW_PAD, -GLOW_PAD)
            ring, radius = 1, 10          # a sávok kifelé, kerekített sarok
        grad = QLinearGradient(inner.topLeft(), inner.bottomRight())
        th = theme.current()
        strength = th["edge_min"] + (1 - th["edge_min"]) * self._level
        # a széltől távolodva halványuló sávok = puha fény (kifelé, ill. maximalizálva befelé)
        for i in range(GLOW_PAD, 0, -1):
            a = int((int(70 * (1 - i / GLOW_PAD) ** 2) + 4) * strength)
            c1, c2 = QColor(*th["edge1"]), QColor(*th["edge2"])
            c1.setAlpha(a)
            c2.setAlpha(a)
            grad.setColorAt(0, c1)
            grad.setColorAt(1, c2)
            p.setPen(QPen(QBrush(grad), 1.2))
            p.setBrush(Qt.NoBrush)
            d = ring * i
            r = radius and radius + i
            p.drawRoundedRect(inner.adjusted(-d, -d, d, d), r, r)
        c1, c2 = QColor(*th["edge1"]), QColor(*th["edge2"])
        c1.setAlpha(int(200 * strength))
        c2.setAlpha(int(200 * strength))
        grad.setColorAt(0, c1)
        grad.setColorAt(1, c2)
        p.setPen(QPen(QBrush(grad), 1.5))
        p.drawRoundedRect(inner, radius and 9, radius and 9)


GHOST = (            # 12×12 pixel-art szellem: X = test, E = szem
    "....XXXX....",
    "..XXXXXXXX..",
    ".XXXXXXXXXX.",
    ".XXXXXXXXXX.",
    "XXXXXXXXXXXX",
    "XXXEEXXEEXXX",
    "XXXEEXXEEXXX",
    "XXXXXXXXXXXX",
    "XXXXXXXXXXXX",
    "XXXXXXXXXXXX",
    "XX.XXX.XXX.X",
    "X...X...X...",
)
GHOST_ALT = (        # a hullámzó alj másik fázisa (animáció)
    "XXXXXXXXXXXX",
    ".XXX.XXX.XX.",
    "..X...X...X.",
)


def paint_ghost(p: QPainter, rect: QRectF, hover: bool, phase: int, bob: float) -> None:
    """Pixel-art szellem puha kék fénnyel; `phase` a szoknya-hullám, `bob` a lebegés (px)."""
    p.setRenderHint(QPainter.Antialiasing)
    th = theme.current()
    halo = QRadialGradient(rect.center(), rect.width() / 2)
    halo.setColorAt(0.45, QColor(*th["halo"], 95 if hover else 55))
    halo.setColorAt(1.0, QColor(*th["halo"], 0))
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(rect)

    rows = list(GHOST)
    if phase:
        rows[9:12] = GHOST_ALT
    px = rect.width() * 0.58 / 12
    x0 = rect.center().x() - 6 * px
    y0 = rect.center().y() - 6 * px + bob
    p.setRenderHint(QPainter.Antialiasing, False)   # éles pixelek
    body = QColor(*(th["body_hover"] if hover else th["body"]))
    eye = QColor(*th["eye"])
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            if ch == ".":
                continue
            p.fillRect(QRectF(x0 + c * px, y0 + r * px, px + 0.5, px + 0.5),
                       eye if ch == "E" else body)


class GhostMark(QWidget):
    """A szellem a kártyán belül; javuló pontszámnál és elfogadott javaslatnál ugrik."""

    def __init__(self, size: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._y = 0.0
        self._hop = QVariantAnimation(self)
        self._hop.setDuration(320)
        self._hop.setStartValue(0.0)
        self._hop.setEndValue(1.0)
        self._hop.valueChanged.connect(self._step)

    def hop(self) -> None:
        if self.isVisible() and not reduced_motion():
            self._hop.stop()
            self._hop.start()

    def _step(self, v: float) -> None:
        self._y = -4 * math.sin(math.pi * v)
        self.update()

    def paintEvent(self, _event) -> None:
        paint_ghost(QPainter(self), QRectF(self.rect()), False, 0, self._y)


class Toast(QWidget):
    """Értesítés a képernyő jobb alsó sarkában, opcionális gombbal; magától eltűnik."""

    def __init__(self) -> None:
        super().__init__()
        _overlay_flags(self, click_through=False)
        self.setFixedWidth(330)
        card = self.card = QWidget(objectName="toast")
        card.setStyleSheet(theme.toast_sheet(theme.current()))
        self._glow = glow_effect(24, 110)
        card.setGraphicsEffect(self._glow)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 10, 12)
        top = QHBoxLayout()
        self.title = QLabel(objectName="t")
        close = QPushButton("✕", objectName="x")
        close.clicked.connect(self.hide)
        top.addWidget(self.title, 1)
        top.addWidget(close)
        lay.addLayout(top)
        self.text = QLabel(wordWrap=True)
        lay.addWidget(self.text)
        self.action = QPushButton()
        lay.addWidget(self.action)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self.hide)
        self._slot = None

    def apply_theme(self) -> None:
        th = theme.current()
        self.card.setStyleSheet(theme.toast_sheet(th))
        self._glow.setColor(QColor(*th["glow"], 110))

    def notify(self, title: str, text: str, action: str | None = None, on_action=None,
               ms: int = 7000) -> None:
        self.title.setText(title)
        self.text.setText(text)
        if self._slot is not None:
            self.action.clicked.disconnect(self._slot)
            self._slot = None
        self.action.setVisible(bool(action))
        if action:
            self.action.setText(action)
            self._slot = lambda: (on_action(), self.hide())
            self.action.clicked.connect(self._slot)
        self.adjustSize()
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 4, geo.bottom() - self.height() - 4)
        fade_in(self)
        self._timer.start(ms)
