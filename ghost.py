"""The ghost: pixel art, colours, the score colour, the poses of its moves and the motion brain.

The Brain decides walking, idle moves, sleep and blinking from a clock it is given (milliseconds),
so it can be tested without Qt timers. The painting helpers draw on any QPainter; `app.Bubble` (the
ghost window) and `ghostpreview.GhostPreview` (Settings) use them.
"""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRadialGradient

# -- settings -----------------------------------------------------------------
COLOR_IDS = ("theme", "white", "lavender", "sky", "rose", "peach", "lemon", "slate", "night")
SIZES = {"s": 17.4, "m": 24.0, "l": 30.0}     # ghost width in logical px; "s" = the old small ghost
MOTIONS = ("lively", "calm", "off")
CORNERS = ("left", "right")
_DEFAULTS = {"color": "theme", "size": "s", "motion": "lively", "score_color": True, "corner": "left"}


def settings_of(cfg: dict) -> dict:
    """The ghost settings from the config; an unknown or wrongly typed value gives the default."""
    def pick(key: str, allowed) -> str:
        v = cfg.get("ghost_" + key)
        return v if isinstance(v, str) and v in allowed else _DEFAULTS[key]
    score = cfg.get("ghost_score_color")
    return {"color": pick("color", COLOR_IDS), "size": pick("size", SIZES),
            "motion": pick("motion", MOTIONS),
            "score_color": score if isinstance(score, bool) else True,
            "corner": pick("corner", CORNERS)}


def score_state(value: int | None) -> str:
    """The same thresholds as the score's own colours (scoreview.value_color)."""
    if value is None or value < 0:
        return "own"
    return "low" if value < 40 else "high" if value >= 70 else "own"


# -- colours ------------------------------------------------------------------
# id -> (body, eye, highlight)
_PALETTE = {
    "white": ("#eef1f7", "#161a26", "#ffffff"),
    "lavender": ("#c7b8ff", "#1d1638", "#f3efff"),
    "sky": ("#8db1ff", "#0e1630", "#e8efff"),
    "rose": ("#f9a8d4", "#3a1028", "#fff0f8"),
    "peach": ("#fdba8c", "#3a1d0c", "#fff3ea"),
    "lemon": ("#fde68a", "#3a300a", "#fffbe8"),
    "slate": ("#9aa3b8", "#141824", "#e9ecf3"),
    "night": ("#343b52", "#bcd2ff", "#ffffff"),
}
_SCORE = {"low": ("#ff6b6b", "#2a0a0a", "#ffe5e5"), "high": ("#5fd38d", "#0b2616", "#e9fff1")}
GLOWS = {"night"}


def colors_for(color_id: str, state: str, th: dict, hover: bool = False
               ) -> tuple[QColor, QColor, QColor, bool]:
    """(body, eye, highlight, glow) for a colour id and a score state ("low" / "own" / "high")."""
    if state in _SCORE:
        body, eye, hl = (QColor(c) for c in _SCORE[state])
        glow = False
    elif color_id in _PALETTE:
        body, eye, hl = (QColor(c) for c in _PALETTE[color_id])
        glow = color_id in GLOWS
    else:                                            # "theme" (and anything unknown)
        body = QColor(*th["body_hover" if hover else "body"])
        return body, QColor(*th["eye"]), QColor("#ffffff"), False
    if hover:
        body = body.lighter(112)
    return body, eye, hl, glow


# -- pixel art ----------------------------------------------------------------
_BODY = ("....WWWW....", "..WWWWWWWW..", ".WWWWWWWWWW.", ".WWWWWWWWWW.") + ("WWWWWWWWWWWW",) * 7
_FEET = (("WWWWWWWWWWWW", "W..WW..WW..W"), ("WWWWWWWWWWWW", ".WW..WW..WW."))
_FACES = {
    "open": ((5, 2, "H"), (5, 3, "E"), (6, 2, "E"), (6, 3, "E"), (5, 8, "H"), (5, 9, "E"), (6, 8, "E"),
             (6, 9, "E")),
    "blink": tuple((6, c, "E") for c in (2, 3, 8, 9)),
    "closed": tuple((6, c, "E") for c in (2, 3, 8, 9)),
    "up": ((4, 2, "H"), (4, 3, "E"), (5, 2, "E"), (5, 3, "E"), (4, 8, "H"), (4, 9, "E"), (5, 8, "E"),
           (5, 9, "E")),
    "happy": ((6, 1, "E"), (5, 2, "E"), (6, 3, "E"), (6, 8, "E"), (5, 9, "E"), (6, 10, "E")),
    "x": tuple((r, c, "E") for r, c in ((4, 1), (4, 3), (5, 2), (6, 1), (6, 3), (4, 8), (4, 10), (5, 9),
                                         (6, 8), (6, 10), (8, 5), (8, 6), (9, 5), (9, 6))),
}
COLS, ROWS = 12, 13


def grid(frame: int, face: str) -> list[str]:
    """12×13 rows: W body, E eye, H eye highlight, . empty. `frame` is the skirt's phase."""
    rows = [list(r) for r in _BODY + _FEET[1 if frame else 0]]
    for r, c, ch in _FACES.get(face, _FACES["open"]):
        rows[r][c] = ch
    if face == "closed":                 # sleeping: a slightly lower lid line than a blink
        rows[6][1] = rows[6][10] = "W"
    return ["".join(r) for r in rows]


def _fill_rows(p: QPainter, x: float, y: float, cell: float, rows, colors: dict) -> None:
    for r, line in enumerate(rows):
        c = 0
        while c < len(line):
            ch = line[c]
            if ch not in colors:
                c += 1
                continue
            e = c
            while e + 1 < len(line) and line[e + 1] == ch:
                e += 1
            # +0.5 so neighbouring cells never leave a hairline gap at fractional sizes
            p.fillRect(QRectF(x + c * cell, y + r * cell, (e - c + 1) * cell + 0.5, cell + 0.5), colors[ch])
            c = e + 1


def paint_ghost_px(p: QPainter, x: float, y: float, cell: float, frame: int, face: str,
                   colors: tuple) -> None:
    """The ghost with its top-left corner at (x, y); `colors` is colors_for(...)."""
    body, eye, hl = colors[0], colors[1], colors[2]
    _fill_rows(p, x, y, cell, grid(frame, face), {"W": body, "E": eye, "H": hl})


_CLOUD_LIGHT, _CLOUD_DARK = QColor("#f2f4fa"), QColor("#5a6380")


def paint_cloud(p: QPainter, x: float, y: float, cell: float, phase: float) -> None:
    """Thought cloud, 11×9 cells from (x, y): a dot, a bigger dot, then the cloud with three dots.
    `phase` (0–1, looping) brings the parts in one after the other."""
    parts = (
        (0.00, ((0, 8, 1, 1, _CLOUD_LIGHT),)),
        (0.17, ((2, 5, 2, 2, _CLOUD_LIGHT),)),
        (0.33, ((5, 0, 2, 1, _CLOUD_LIGHT), (8, 0, 2, 1, _CLOUD_LIGHT), (4, 1, 7, 2, _CLOUD_LIGHT),
                (5, 3, 5, 1, _CLOUD_LIGHT), (5, 2, 1, 1, _CLOUD_DARK), (7, 2, 1, 1, _CLOUD_DARK),
                (9, 2, 1, 1, _CLOUD_DARK))),
    )
    for start, rects in parts:
        local = (phase - start) % 1.0
        if local > 0.85:                 # each part is off for a short moment, then comes back
            continue
        for cx, cy, w, h, col in rects:
            p.fillRect(QRectF(x + cx * cell, y + cy * cell, w * cell + 0.5, h * cell + 0.5), col)


_Z = ("WWWW", "..W.", ".W..", "WWWW")


def paint_zzz(p: QPainter, x: float, y: float, cell: float, phase: float) -> None:
    """Three rising 'z' letters (sleeping); (x, y) is where they start (bottom-left)."""
    col = QColor("#cfd8ff")
    for i in range(3):
        t = (phase + i / 3) % 1.0
        alpha = int(255 * min(1.0, t * 5) * (1.0 - t))
        if alpha <= 0:
            continue
        c = QColor(col)
        c.setAlpha(alpha)
        size = cell * (0.8 + 0.2 * (i % 2))
        _fill_rows(p, x + t * 5 * cell, y - 4 * size - t * 8 * cell, size, _Z, {"W": c})


_BANG = ("W.WWW", "W...W", "W..W.", ".....", "W..W.")


def paint_bang(p: QPainter, x: float, y: float, cell: float) -> None:
    """The red "!?" above the head (freak out), 5×5 cells from (x, y)."""
    _fill_rows(p, x, y, cell, _BANG, {"W": QColor("#ff6b6b")})


_SPARK = ((".....", ".....", "..W..", ".....", "....."), (".....", "..W..", ".WWW.", "..W..", "....."))
_NOTE = (".WWWWW.", "WWWWWWW", "WEWEWEW", ".WWWWW.", ".W.....")
SPARK_MS = 900          # the spark's twinkle: small and big in turns


def paint_signs(p: QPainter, x: float, y: float, cell: float, colors: tuple, suggest: bool, note: bool,
                big: bool, left: bool) -> None:
    """The signs beside the head of the ghost at (x, y), in its own colours: a twinkling spark
    (suggestions for the next prompt are ready) and a small speech bubble (the last answer can be
    rated). One sign sits on the right, or with `left` on the left; with both, the spark is on the left
    (with `left` only the spark shows)."""
    col = {"W": colors[0], "E": colors[1]}
    if suggest:
        on_left = left or note
        _fill_rows(p, x + (-4 if on_left else 11) * cell, y - 5 * cell, cell, _SPARK[1 if big else 0], col)
    if note and not (left and suggest):
        rows = [r[::-1] for r in _NOTE] if left else _NOTE
        _fill_rows(p, x + (-4 if left else 9) * cell, y - 5 * cell, cell, rows, col)


# -- poses ----------------------------------------------------------------------
DURATION_MS = {"hop": 800, "flip": 950, "freak": 1100}
# where the pose turns and scales around, as a fraction of the ghost (x, y)
ORIGIN = {"hop": (0.5, 1.0), "flip": (0.5, 0.55), "freak": (0.5, 1.0)}
_REST = (0.0, 0.0, 0.0, 1.0, 1.0)
# (time 0–1, (dx, dy as a fraction of the ghost's width / height, rotation°, scale x, scale y))
_KEYS = {
    "hop": ((0, _REST), (.12, (0, 0, 0, 1.15, .85)), (.30, (0, -.55, 0, .92, 1.08)),
            (.48, (0, 0, 0, 1.12, .88)), (.64, (0, -.35, 0, 1, 1)), (.82, (0, 0, 0, 1.06, .94)),
            (1, _REST)),
    "flip": ((0, _REST), (.12, (0, 0, 0, 1.18, .8)), (.25, (0, -.6, 0, 1, 1)),
             (.55, (0, -1.0, -200, 1, 1)), (.80, (0, -.2, -360, 1, 1)), (.90, (0, 0, -360, 1.12, .88)),
             (1, (0.0, 0.0, -360.0, 1.0, 1.0))),
    "freak": ((0, _REST), (.08, (-.12, -.22, -9, 1, 1)), (.16, (.12, 0, 9, 1, 1)),
              (.24, (-.12, -.26, -9, 1, 1)), (.32, (.12, 0, 9, 1, 1)), (.40, (-.10, -.20, -7, 1, 1)),
              (.48, (.10, 0, 7, 1, 1)), (.56, (-.08, -.10, 0, 1, 1)), (.64, (.08, 0, 0, 1, 1)),
              (.72, (-.04, 0, 0, 1, 1)), (.80, (.04, 0, 0, 1, 1)), (1, _REST)),
}


def pose(action: str, t: float) -> tuple[float, float, float, float, float]:
    """The pose of a move at progress t (0–1); an unknown move or no move is the rest pose."""
    keys = _KEYS.get(action)
    if not keys:
        return _REST
    t = max(0.0, min(1.0, t))
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t <= t1:
            u = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            u = u * u * (3 - 2 * u)                       # ease in and out within a segment
            return tuple(float(x + (y - x) * u) for x, y in zip(a, b))
    return tuple(float(v) for v in keys[-1][1])


# -- the motion brain ---------------------------------------------------------
INSET = 10.0            # px from the edge's end at the corner
SPEED = 0.045           # px per ms while walking
IDLE_MS = (5000, 9000)  # a closed, lively ghost does something this often
SLEEP_MS = 120_000      # without interaction it falls asleep (closed, lively)
BLINK_MS = (2400, 5400)
BLINK_LEN = 140
_FACE_OF = {"hop": "happy", "flip": "happy", "freak": "x"}


class Brain:
    """Where the ghost is along its edge and what it is doing. `x` is px from the edge's left end."""

    def __init__(self, motion: str, corner: str, rng: random.Random | None = None) -> None:
        self.motion = motion if motion in MOTIONS else "lively"
        self.corner = corner if corner in CORNERS else "left"
        self.rng = rng or random.Random()
        self.x: float | None = None
        self.face_dir = 1
        self.frame = 0
        self.face = "open"
        self.action: str | None = None
        self.sleeping = False
        self.thinking = False
        self.held = False
        self._start = 0.0
        self._target: float | None = None
        self._returning = False
        self._pause_until = 0.0
        self._next_idle: float | None = None
        self._last_touch: float | None = None
        self._next_blink: float | None = None
        self._blink_end = 0.0
        self._last_frame = 0.0
        self._last_tick: float | None = None
        self._bounds = (INSET, INSET)

    # -- inputs ---------------------------------------------------------------
    def configure(self, motion: str, corner: str) -> None:
        self.motion = motion if motion in MOTIONS else "lively"
        self.corner = corner if corner in CORNERS else "left"
        self._target, self._returning = None, False
        if self.motion != "lively":
            self.sleeping = False

    def react(self, name: str, now_ms: float) -> None:
        """A move on request: "hop", "flip", "freak" or "walk". Motion "off" ignores them, and so
        does a held ghost."""
        if self.motion == "off" or self.held:
            return
        self.touch(now_ms)
        if name == "walk":
            lo, hi = self._bounds
            if not self.action and hi > lo:
                self._target = self.rng.uniform(lo, hi)
                self._returning = False
                self._pause_until = 0.0
            return
        if name in DURATION_MS:
            self.action, self._start = name, now_ms
            self._target, self._returning = None, False

    def set_thinking(self, on: bool) -> None:
        self.thinking = bool(on)

    def hold(self, on: bool, now_ms: float) -> None:
        """Stands still where it is until it is let go; a walk then goes on, a jump does not."""
        self.held = on
        self.touch(now_ms)
        if on:
            self.action = None

    def touch(self, now_ms: float) -> None:
        """An interaction (hover, click, typing): it wakes up and the sleep timer restarts."""
        self._last_touch = now_ms
        self.sleeping = False

    def action_progress(self, now_ms: float) -> float:
        if not self.action:
            return 0.0
        return max(0.0, min(1.0, (now_ms - self._start) / DURATION_MS[self.action]))

    # -- the clock ------------------------------------------------------------
    def tick(self, now_ms: float, edge_len: float, ghost_w: float, open_: bool) -> bool:
        """Advances to `now_ms`; True when something visible changed."""
        lo = INSET
        hi = max(lo, edge_len - INSET - ghost_w)
        self._bounds = (lo, hi)
        corner = lo if self.corner == "left" else hi
        dt = 0.0 if self._last_tick is None else max(0.0, min(50.0, now_ms - self._last_tick))
        self._last_tick = now_ms
        changed = False
        if self.x is None:
            self.x, changed = corner, True
        if self._last_touch is None:
            self._last_touch = now_ms
        if self._next_idle is None:
            self._next_idle = now_ms + self.rng.uniform(*IDLE_MS)
        if self._next_blink is None:
            self._next_blink = now_ms + self.rng.uniform(*BLINK_MS)
        if self.x < lo or self.x > hi:                 # the edge got shorter (window resized)
            self.x, changed = max(lo, min(hi, self.x)), True
        if self.action and now_ms - self._start >= DURATION_MS[self.action]:
            self.action, changed = None, True
        if self.held:
            face = "up" if self.thinking else "open"
            changed = changed or face != self.face
            self.face = face
            return changed
        lively, can_move = self.motion == "lively", self.motion != "off"
        if open_:
            self._target, self._returning = None, False
            if self.sleeping:
                self.sleeping, changed = False, True
        if (lively and not open_ and not self.action and not self.sleeping and self._target is None
                and now_ms >= self._next_idle):
            r = self.rng.random()
            if r < 0.65:
                if hi > lo:
                    self._target, self._returning = self.rng.uniform(lo, hi), False
            else:
                touched = self._last_touch
                self.react("hop" if r < 0.87 else "flip", now_ms)
                self._last_touch = touched             # an idle move is not an interaction
            self._next_idle = now_ms + self.rng.uniform(*IDLE_MS)
            changed = True
        if (lively and not open_ and not self.sleeping and not self.action and self._target is None
                and not self.thinking and now_ms - self._last_touch >= SLEEP_MS
                and abs(self.x - corner) < 0.5):
            self.sleeping, changed = True, True
        target = corner if self._target is None else self._target
        if self.action or self.sleeping or now_ms < self._pause_until:
            target = self.x
        target = max(lo, min(hi, target))
        dx = target - self.x
        if not can_move:
            if self.x != corner:
                self.x, changed = corner, True
        elif abs(dx) > 0.8:
            self.x += (1 if dx > 0 else -1) * min(abs(dx), SPEED * dt)
            self.face_dir = 1 if dx > 0 else -1
            if now_ms - self._last_frame > 150:
                self.frame ^= 1
                self._last_frame = now_ms
            changed = True
        else:
            self.x = target
            if self._target is not None and now_ms >= self._pause_until and not self.action:
                if not self._returning:
                    self._returning, self._target = True, corner
                    self._pause_until = now_ms + 1200
                else:
                    self._target, self._returning, self.face_dir = None, False, 1
                changed = True
            if not self.sleeping and now_ms - self._last_frame > 520:
                self.frame ^= 1
                self._last_frame = now_ms
                changed = True
        face = (_FACE_OF[self.action] if self.action else "closed" if self.sleeping
                else "up" if self.thinking else "open")
        if can_move and face == "open" and now_ms >= self._next_blink:
            self._blink_end = now_ms + BLINK_LEN
            self._next_blink = now_ms + self.rng.uniform(*BLINK_MS)
        if face == "open" and now_ms < self._blink_end:
            face = "blink"
        if face != self.face:
            self.face, changed = face, True
        return changed


def paint_ghost_window(p: QPainter, brain: Brain, colors: tuple, gx: float, gy: float,
                       w: float, h: float, now: float, motion: str) -> None:
    """The ghost at its resting place (gx, gy) with its current move, bob and overlays; shared by
    the ghost window and the Settings preview."""
    cell = w / COLS
    if colors[3]:                  # "night": a soft light, only inside its box (a translucent pixel
        p.save()                   # catches clicks, so a halo around it would swallow the app's)
        p.setClipRect(QRectF(gx, gy, w, h))
        halo = QRadialGradient(QPointF(gx + w / 2, gy + h / 2), w)
        c = QColor(188, 210, 255, 110)
        halo.setColorAt(0.3, c)
        c.setAlpha(0)
        halo.setColorAt(1.0, c)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(gx + w / 2, gy + h / 2), w, w)
        p.restore()
    dx = dy = rot = 0.0
    sx = sy = 1.0
    ox, oy = 0.5, 1.0
    if brain.action:
        dx, dy, rot, sx, sy = pose(brain.action, brain.action_progress(now))
        ox, oy = ORIGIN[brain.action]
    elif brain.sleeping and motion != "off":
        breathe = 0.05 * math.sin(now / 2600 * 2 * math.pi)
        sx, sy = 1 + breathe, 1 - breathe
    elif motion != "off":
        dy = -0.06 * (0.5 - 0.5 * math.cos(now / 2200 * 2 * math.pi))
    p.save()
    p.setRenderHint(QPainter.Antialiasing, bool(rot))     # crisp pixels unless it is turning
    p.translate(gx + w * ox + dx * w, gy + h * oy + dy * h)
    p.rotate(rot)
    p.scale(sx * brain.face_dir, sy)
    p.translate(-w * ox, -h * oy)
    paint_ghost_px(p, 0, 0, cell, brain.frame, brain.face, colors)
    p.restore()
    p.setRenderHint(QPainter.Antialiasing, False)
    if brain.thinking:
        phase = 0.5 if motion == "off" else (now % 1500) / 1500
        paint_cloud(p, gx + 0.62 * w, gy + 0.14 * h - 9 * cell, cell, phase)
    if brain.sleeping:
        paint_zzz(p, gx + 0.68 * w, gy + 0.22 * h, cell, (now % 2400) / 2400)
    if brain.action == "freak":
        paint_bang(p, gx + w / 2 - 2.5 * cell + dx * w, gy - 6 * cell + dy * h, cell)
