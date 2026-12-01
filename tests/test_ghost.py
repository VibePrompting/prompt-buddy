"""The ghost: pixel art, colours, the score colour, move poses and the motion brain.

Run:
    python tests/test_ghost.py

No API calls and no screen (offscreen). Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import ghost  # noqa: E402
import theme  # noqa: E402

FAILS: list[str] = []
DEFAULTS = {"color": "theme", "size": "s", "motion": "lively", "score_color": True, "corner": "left"}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_settings() -> None:
    print("Settings")
    check("defaults from an empty config", ghost.settings_of({}) == DEFAULTS, str(ghost.settings_of({})))
    check("config.DEFAULTS has the five keys", ghost.settings_of(config.DEFAULTS) == DEFAULTS)
    bad = ghost.settings_of({"ghost_size": "xl", "ghost_motion": 3, "ghost_color": "red",
                             "ghost_corner": None, "ghost_score_color": "yes"})
    check("bad_config_values_fall_back", bad == DEFAULTS, str(bad))
    good = ghost.settings_of({"ghost_size": "l", "ghost_motion": "calm", "ghost_color": "night",
                              "ghost_corner": "right", "ghost_score_color": False})
    check("valid values are kept", good == {"color": "night", "size": "l", "motion": "calm",
                                            "score_color": False, "corner": "right"}, str(good))
    check("no red or green colour", not {"red", "green"} & set(ghost.COLOR_IDS))
    check("theme first", ghost.COLOR_IDS[0] == "theme" and len(ghost.COLOR_IDS) == 9)
    check("sizes", ghost.SIZES == {"s": 17.4, "m": 24.0, "l": 30.0})


def test_score_state() -> None:
    print("Score state")
    cases = {None: "own", -1: "own", 0: "low", 39: "low", 40: "own", 69: "own", 70: "high", 100: "high"}
    got = {k: ghost.score_state(k) for k in cases}
    check("thresholds 40 / 70", got == cases, str(got))


def test_grid() -> None:
    print("Pixel art")
    g = ghost.grid(0, "open")
    check("13 rows of 12", len(g) == 13 and all(len(r) == 12 for r in g))
    check("the x face differs from open", ghost.grid(0, "x") != g)
    other = ghost.grid(1, "open")
    check("the two frames differ only in the skirt", g[:11] == other[:11] and g[11:] != other[11:])
    faces = {f: ghost.grid(0, f) for f in ("open", "blink", "happy", "x", "up", "closed")}
    check("every face is distinct but blink/closed",
          len({tuple(v) for k, v in faces.items() if k != "closed"}) == 5)


def test_colors() -> None:
    print("Colours")
    th = theme.current()
    body, eye, hl, glow = ghost.colors_for("theme", "own", th)
    check("theme colour = the theme's body", (body.red(), body.green(), body.blue()) == tuple(th["body"]))
    check("theme eye = the theme's eye", (eye.red(), eye.green(), eye.blue()) == tuple(th["eye"]))
    hover = ghost.colors_for("theme", "own", th, hover=True)[0]
    check("theme hover = body_hover", (hover.red(), hover.green(), hover.blue()) == tuple(th["body_hover"]))
    check("night glows", ghost.colors_for("night", "own", th)[3] is True)
    check("low = red", ghost.colors_for("sky", "low", th)[0].name() == "#ff6b6b")
    check("high = green", ghost.colors_for("sky", "high", th)[0].name() == "#5fd38d")
    check("own = its colour", ghost.colors_for("lavender", "own", th)[0].name() == "#c7b8ff")
    check("an unknown colour falls back to the theme",
          ghost.colors_for("nope", "own", th)[0].name() == body.name())
    check("a red night does not glow", ghost.colors_for("night", "low", th)[3] is False)


def test_poses() -> None:
    print("Poses")
    check("hop starts at rest", ghost.pose("hop", 0.0) == (0.0, 0.0, 0.0, 1.0, 1.0), str(ghost.pose("hop", 0.0)))
    check("hop ends at rest", ghost.pose("hop", 1.0) == (0.0, 0.0, 0.0, 1.0, 1.0))
    check("hop goes up", min(ghost.pose("hop", i / 50)[1] for i in range(51)) < -0.4)
    f = ghost.pose("flip", 1.0)
    check("flip ends a full turn down", f[2] == -360 and f[1] == 0, str(f))
    check("freak shakes sideways", max(abs(ghost.pose("freak", i / 50)[0]) for i in range(51)) > 0.1)
    check("durations", ghost.DURATION_MS == {"hop": 800, "flip": 950, "freak": 1100})
    check("an unknown move is rest", ghost.pose("nope", 0.5) == (0.0, 0.0, 0.0, 1.0, 1.0))


def run(brain: ghost.Brain, ms: float, edge: float = 400.0, w: float = 17.4, open_: bool = False,
        start: float = 0.0, step: float = 33.0) -> list[tuple]:
    out, now = [], start
    while now <= start + ms:
        brain.tick(now, edge, w, open_)
        out.append((now, brain.x, brain.action, brain.sleeping))
        now += step
    return out


def test_brain() -> None:
    print("The motion brain")
    off = ghost.Brain("off", "left", random.Random(1))
    trace = run(off, 60_000)
    check("off: never moves", len({round(x, 3) for _, x, _, _ in trace}) == 1 and trace[0][1] == 10,
          str(trace[0][1]))
    check("off: never starts a move", all(a is None for _, _, a, _ in trace))
    check("off: never sleeps", not any(s for *_, s in trace))

    live = ghost.Brain("lively", "left", random.Random(2))
    trace = run(live, 10_000)
    moved = any(a is not None for _, _, a, _ in trace) or len({round(x) for _, x, _, _ in trace}) > 1
    check("lively, closed: moves within 10 s", moved)

    opened = ghost.Brain("lively", "left", random.Random(3))
    trace = run(opened, 200_000, open_=True)
    check("open: never walks", len({round(x, 3) for _, x, _, _ in trace}) == 1)
    check("open: never sleeps", not any(s for *_, s in trace))
    check("open: no idle move", all(a is None for _, _, a, _ in trace))

    calm = ghost.Brain("calm", "left", random.Random(4))
    trace = run(calm, 200_000)
    check("calm: no walk, idle move or sleep",
          len({round(x, 3) for _, x, _, _ in trace}) == 1 and all(a is None for _, _, a, _ in trace)
          and not any(s for *_, s in trace))
    calm.react("hop", 200_100)
    check("calm: still reacts", calm.action == "hop")

    sleepy = ghost.Brain("lively", "left", random.Random(5))
    sleepy._next_idle = float("inf")              # no idle moves: only the sleep timer runs
    run(sleepy, 121_000, step=500)
    check("lively, closed, 121 s idle: asleep", sleepy.sleeping)
    sleepy.react("hop", 121_500)
    check("a reaction wakes it", not sleepy.sleeping and sleepy.action == "hop")
    sleepy.touch(130_000)
    check("touch keeps it awake", not sleepy.sleeping)

    narrow = ghost.Brain("lively", "left", random.Random(6))
    trace = run(narrow, 30_000, edge=20)
    check("narrow_edge_stays_put", len({round(x, 3) for _, x, _, _ in trace}) == 1 and trace[0][1] == 10,
          str(sorted({round(x, 1) for _, x, _, _ in trace})[:5]))

    right = ghost.Brain("off", "right", random.Random(7))
    right.tick(0, 400, 17.4, False)
    check("right corner", abs(right.x - (400 - 10 - 17.4)) < 1e-6, str(right.x))

    act = ghost.Brain("lively", "left", random.Random(8))
    act.react("flip", 1000)
    check("progress mid-move", 0.45 < act.action_progress(1000 + 475) < 0.55)
    act.tick(1000 + 960, 400, 17.4, True)
    check("the move ends after its duration", act.action is None)
    act.react("walk", 3000)
    run(act, 3000, start=3000, open_=False)
    check("walk on request moves it", act.x != 10 or act._returning)

    think = ghost.Brain("off", "left", random.Random(9))
    think.set_thinking(True)
    think.tick(0, 400, 17.4, False)
    check("thinking: eyes up", think.thinking and think.face == "up")
    think.set_thinking(False)
    think.tick(33, 400, 17.4, False)
    check("done thinking: eyes open", think.face == "open")


def test_paint() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    print("Painting")
    th = theme.current()
    colors = ghost.colors_for("lavender", "own", th)
    img = QImage(60, 60, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    ghost.paint_ghost_px(p, 0, 0, 2.0, 0, "open", colors)
    p.end()
    check("a body pixel has the body colour", img.pixelColor(12, 10).name() == "#c7b8ff",
          img.pixelColor(12, 10).name())
    check("the corner of the grid stays transparent", img.pixelColor(0, 0).alpha() == 0)
    check("an eye pixel has the eye colour", img.pixelColor(2 * 3 + 1, 2 * 6 + 1).name() == colors[1].name(),
          img.pixelColor(7, 13).name())
    for name, fn in (("cloud", lambda q: ghost.paint_cloud(q, 0, 0, 2.0, 0)),
                     ("zzz", lambda q: ghost.paint_zzz(q, 0, 30, 2.0, 0.5)),
                     ("bang", lambda q: ghost.paint_bang(q, 0, 0, 2.0))):
        img.fill(Qt.transparent)
        q = QPainter(img)
        fn(q)
        q.end()
        drawn = any(img.pixelColor(x, y).alpha() for x in range(60) for y in range(60))
        check(f"{name} draws something", drawn)


def main() -> int:
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    test_paint()
    test_settings()
    test_score_state()
    test_grid()
    test_colors()
    test_poses()
    test_brain()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
