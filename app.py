"""Prompt Buddy – input panel over the Claude input box."""

from __future__ import annotations

import difflib
import html
import math
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
from collections import OrderedDict

# uiautomation already sets the DPI mode; Qt's own attempt is just noise
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.window=false")

from PySide6.QtCore import (QElapsedTimer, QEvent, QLockFile, QPoint, QRect, QRectF, Qt,
                            QThread, QTimer, QUrl, QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QPainter,
                           QPixmap, QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPlainTextEdit, QPushButton,
                               QScrollArea, QStackedWidget, QSystemTrayIcon, QTextBrowser,
                               QTextEdit, QToolButton, QToolTip, QVBoxLayout, QWidget)

import analyzer
import chameleon
import completer
import config
import fieldreader
import ghost
import guide
import history
import i18n
import jev_client
import journal
import lang
import modes
import nextprompt
import weekly
from learner import Learner
import promptlog
import providers
import recommender
import relevance
import saved
import theme
import tools_catalog
import usage
import vault
import vault_reader
from flowlayout import FlowLayout
from glass import CardFrame, EdgeGlow, GhostMark, Toast, fade_in, glow_effect, paint_ghost
from fixlist import FixList
from ghostpreview import GhostPreview
from guidecard import GuideBar, ScoreChip, SpeechBubble
from i18n import t
from scoreview import ScoreView
from tracker import (ClaudeTracker, PassKey, State, assistant_of, frame_rect, project_input, project_text,
                     window_rect)
from winevents import WindowWatcher
from winutil import (foreground_is, grab_screen, key_combo, keys_held, reduced_motion, set_foreground,
                     type_char)

COVER_TICK_MS = 600         # "Chameleon": how often the box's colour is read and the cover may come back
MERGE_S = 1.5               # keys found in the app's field this soon after we took the keyboard were meant for us
SENT_S = 3.0                # the app may clear the sent text this late
GRAB_TRIES, GRAB_REST_S = 5, 30.0       # Windows refuses the keyboard this many times: rest, a click still works
HANDING_S = 0.4
PASS_REST_S = 1.0           # after a key handed to the app its field keeps the keyboard this long
PANEL_PAD = 14      # transparent edge of the panel; the frame glows in it
RESIZE_SETTLE_MS = 150
SUGG_KEPT_MAX = 8   # windows whose last next-prompt suggestions are kept
RED, GREEN = "#ff7b7b", "#7fd99a"       # colours of the native settings window


class SuggestionBubble(QFrame):
    """Bubble for the active suggestion under the highlighted part (like the iPhone autocorrect):
    the suggested replacement, its number, and Tab ✓ / Shift+Tab ✕ (two buttons for the mouse)."""

    def __init__(self, parent: QWidget, on_accept, on_reject) -> None:
        super().__init__(parent, objectName="tip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(9, 5, 5, 5)
        lay.setSpacing(6)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.text = QLabel(objectName="tipText")
        self.text.setTextFormat(Qt.RichText)
        self.text.setWordWrap(True)
        self.hint = QLabel(objectName="tipHint")
        col.addWidget(self.text)
        col.addWidget(self.hint)
        lay.addLayout(col, 1)
        ok = self.ok = QPushButton("✓", objectName="mini")
        ok.clicked.connect(on_accept)
        no = self.no = QPushButton("✕", objectName="mini")
        no.clicked.connect(on_reject)
        self.retranslate()
        lay.addWidget(ok, 0, Qt.AlignTop)
        lay.addWidget(no, 0, Qt.AlignTop)
        self.hide()

    def retranslate(self) -> None:
        self.ok.setToolTip(t("accept_tip"))
        self.no.setToolTip(t("reject_tip"))

    def show_edit(self, e: dict, n: int, total: int, category: str) -> None:
        dim = theme.current()["tip_hint_rich"]
        if e["op"] == "replace":
            self.text.setText(self._change_html(e["find"], e["replace"], dim))
        else:
            self.text.setText(f"+ <b>{html.escape(e['replace'])}</b>  <span style='color:{dim}'>"
                              f"{t("at_end")}</span>")
        self.hint.setText(f"{n}/{total} · {category} · Tab ✓  Shift+Tab ✕")
        self.setToolTip(e["reason"])

    @staticmethod
    def _change_html(find: str, replace: str, dim: str) -> str:
        """Only the change is highlighted: the unchanged start and end faintly, shortened to one
        word, the old part struck through, the new one in bold (2026-11-12: showing the whole
        replacement in bold made the suggestion look like the user's own text)."""
        p = analyzer.edit_parts(find, replace)
        if not p["old"].strip() and not p["new"].strip():      # only whitespace changes
            return f"→ <b>{html.escape(replace)}</b>"
        head, tail = _elided(p["head"], True), _elided(p["tail"], False)
        old, new = p["old"].strip(), p["new"]
        out = f"<span style='color:{dim}'>{html.escape(head)}</span>" if head else ""
        if old:
            if head and (p["head"][-1:].isspace() or p["old"][:1].isspace()):
                out += " "
            out += f"<s>{html.escape(old)}</s>"
            if new.strip():
                out += f" → <b>{html.escape(new.strip())}</b>"
            gap = (new.strip() and new[-1:].isspace()) or p["old"][-1:].isspace()
        else:
            out += ("" if head else "→ ") + f"<b>{html.escape(new)}</b>"
            gap = False
        if tail:
            gap = gap or p["tail"][:1].isspace()
            out += f"{' ' if gap else ''}<span style='color:{dim}'>{html.escape(tail)}</span>"
        return out


COMPLETE_PAUSE_MS = 350      # typing pause before the AI continuation (Haiku ~1 s)
# The expensive round (questions + blue suggestions) runs less often than scoring: until 2026-11-12
# it restarted after every 1 s pause, and the next keystroke threw away the result of about two
# thirds of the paid calls. Now only after a longer pause, and only on a substantive change (substantive_change).
DEEP_PAUSE_MS = 2500
DEEP_MIN_WORDS = 8           # this many new or changed words is a substantive change
COMPLETE_MIN_CHARS = 8       # no AI continuation below this much text
DOUBLE_TAB_S = 0.4           # two Tabs within this = accept the whole suggestion
SUGGEST_MAX = 10             # the Saved tab suggests this many related prompts for the current one
GUIDE_SETTLE_MS = 120        # while typing the step bar waits this long, so it does not flicker
VIEWS = ("fixes", "questions", "score", "rewrite", "saved")   # the cards of "Ghost only"
CARD_MAX_W = 460             # their width (less on a narrow input box)
GONE_S = 10                  # a text that left the field counts as sent if the chat shows it within this
MENU_REOPEN_S = 0.25         # the click that closes the ghost's menu must not open it again
PERCH_SIZE = 30              # size of the ghost sitting on top of the card
PERCH_TOP = 32               # the panel's top edge sits above it, so the ghost is not cut off

MINDEGY = "(mindegy)"   # per the user the question does not matter: logged, but not used in the rewrite


def _provider_tip(res: dict) -> str:
    """The score tooltip: who scored it, how long it took (and the comparison / fallback data)."""
    names = {"haiku": "Claude Haiku 4.5", "jev": "Jev (TypeSafe)"}
    tip = t("scored_by", name=names.get(res.get("provider"), "—"))
    if res.get("latency_ms") is not None:
        tip += f" · {res['latency_ms']} ms"
    if res.get("fallback"):
        tip += "\n" + t("fallback", msg=res["fallback"])
    cmp_ = res.get("compare") or {}
    if cmp_.get("jev") and "score" in cmp_["jev"] and "score" in cmp_.get("haiku", {}):
        tip += "\n" + t("compare", h=cmp_["haiku"]["score"], hms=cmp_["haiku"]["ms"],
                         j=cmp_["jev"]["score"], jms=cmp_["jev"]["ms"])
    elif cmp_.get("jev", {}).get("error"):
        tip += f"\nJev: {cmp_['jev']['error']}"
    return tip


# sentence boundary: a space or line break AFTER punctuation (the decimal point in "v3.5" is not one)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")


def _sentences(text: str) -> int:
    return sum(1 for s in _SENTENCE_SPLIT.split(text) if re.search(r"[^\W_]", s))


def substantive_change(old: str, new: str) -> bool:
    """Is the change substantive compared with the text of the last expensive round: at least
    DEEP_MIN_WORDS new or changed words, or a new sentence. A typo fix, punctuation or whitespace is not."""
    if not old.strip():
        return bool(new.strip())
    a, b = old.lower().split(), new.lower().split()
    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in
                  difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal")
    return changed >= DEEP_MIN_WORDS or _sentences(new) > _sentences(old)


def _elided(text: str, last: bool) -> str:
    """The unchanged part shortened to one word: its end ("…funkció") or its start."""
    words = text.split()
    if not words:
        return ""
    more = "…" if len(words) > 1 else ""
    return more + words[-1] if last else words[0] + more


def _change_text(e: dict) -> str:
    """A one-line plain-text form of the suggestion for the step bar and the hover tooltip:
    only the change, as in the bubble ("…funkció + [file/module name]", "müködik → működik")."""
    if e["op"] != "replace":
        return f"+ {e['replace']} {t('at_end')}"
    p = analyzer.edit_parts(e["find"], e["replace"])
    old, new = p["old"].strip(), p["new"].strip()
    if not old and not new:                                   # only whitespace changes
        return f"→ {e['replace']}"
    if old and new:
        return f"{old} → {new}"
    if old:
        return f"– {old}"
    head = _elided(p["head"], True)
    return f"{head} + {new}" if head else f"+ {new} {_elided(p['tail'], False)}".rstrip()


def _category(cat: str) -> str:
    """Display name of a fix category in the interface language (the id itself if unknown)."""
    label = t("cat_" + cat)
    return cat if label == "cat_" + cat else label


def _with_prefs(context: str, prefs: str) -> str:
    """The habits learned from the log (if any), after the context cards."""
    return f"{context}\n\n{prefs}" if prefs else context


def _with_notes(context: str, block: str) -> str:
    """The excerpts of the user's own vault notes (if any), after the cards and the habits."""
    return f"{context}\n\n{block}" if block else context


def _answer_of(q: dict) -> str:
    """A question's answer: the selected options and the own answer, separated by semicolons."""
    return "; ".join(q["sel"] + ([q["own"]] if q["own"] else []))


def _is_answered(q: dict) -> bool:
    return bool(q["mindegy"] or q["sel"] or q["own"])


def to_logical(x: int, y: int, screens=None) -> tuple[float, float]:
    """Physical pixels -> Qt logical pixels using the scale of the screen at (or nearest to) the point.
    Qt keeps a screen's physical corner and scales only its size, so the corner is the fixed point."""
    def away(s) -> float:
        g, dpr = s.geometry(), s.devicePixelRatio()
        return (max(g.x() - x, 0, x - g.x() - g.width() * dpr)
                + max(g.y() - y, 0, y - g.y() - g.height() * dpr))
    screen = min(screens or QGuiApplication.screens(), key=away)
    g, dpr = screen.geometry(), screen.devicePixelRatio()
    return g.x() + (x - g.x()) / dpr, g.y() + (y - g.y()) / dpr


class Worker(QThread):
    """Background thread for the API calls; the Panel drops stale answers by seq."""

    done = Signal(int, object, str)   # (seq, result, error message)

    def __init__(self, seq: int, fn) -> None:
        super().__init__()
        self.seq, self.fn = seq, fn

    def run(self) -> None:
        try:
            self.done.emit(self.seq, self.fn(), "")
        except analyzer.AnalysisError as exc:
            self.done.emit(self.seq, None, str(exc))
        except Exception as exc:
            self.done.emit(self.seq, None, f"{type(exc).__name__}: {exc}")


class Bubble(QWidget):
    """The ghost: sits on the input box's top edge (on the card's while the panel is open), opens
    the panel on a click, walks now and then, and shows the score with its colour (see ghost.py)."""

    JUMP_MS = 480           # the arc between the input box and the card
    FADE_MS = 500           # the score colour's change
    TICK_MS = 33

    def __init__(self, on_click, cfg: dict | None = None) -> None:
        super().__init__()
        self._on_click = on_click
        self._hover = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Prompt Buddy")
        self._pending = False
        self._suggest = False
        self._open = False
        self._state = "own"                     # score colour: "low" / "own" / "high"
        self._score = -1
        self._anchor: tuple[float, float, float] | None = None
        self._jump: tuple[float, float, float] | None = None   # (from x, from y, start ms)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._s = ghost.settings_of(cfg or {})
        self._brain = ghost.Brain(self._motion(), self._s["corner"])
        self._colors = self._target_colors()
        self._from_colors = self._colors
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(self.FADE_MS)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(self._fade_step)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)
        self._apply_size()

    # -- settings and geometry --------------------------------------------------
    def _now(self) -> float:
        return float(self._clock.elapsed())

    def _motion(self) -> str:
        return "off" if reduced_motion() else self._s["motion"]

    def _apply_size(self) -> None:
        self._w = ghost.SIZES[self._s["size"]]
        self._cell = self._w / ghost.COLS
        self._h = self._cell * ghost.ROWS
        self.setFixedSize(math.ceil(self._w * 2.8), math.ceil(self._h * 2.6))
        self._gx = 0.6 * self._w                       # the ghost's resting place in the window
        self._gy = self.height() - self._h - 2

    def apply_settings(self, cfg: dict) -> None:
        """The ghost settings changed (Settings saved)."""
        self._s = ghost.settings_of(cfg)
        self._brain.configure(self._motion(), self._s["corner"])
        self._brain.x = None                           # back to its corner
        self._apply_size()
        self._recolor(react=False)
        self._advance()

    def ghost_rect(self) -> QRectF:
        """The ghost's pixels in window coordinates (only these take a click)."""
        return QRectF(self._gx, self._gy, self._w, self._h)

    def ghost_global_rect(self) -> QRectF:
        return self.ghost_rect().translated(self.x(), self.y())

    def set_anchor(self, left: float, right: float, top: float, open_: bool) -> None:
        """The edge it sits on (logical px): the input box, or the card while the panel is open.
        A change between the two is a jump; a moved window just moves it."""
        if open_ != self._open:
            if self._anchor is not None:
                g = self.ghost_global_rect()
                self._jump = (g.left(), g.top(), self._now())
            self._open = open_
            self._brain.x = None
            self._brain.touch(self._now())
        self._anchor = (left, right, top)
        self._advance()

    def _jump_done(self) -> None:
        self._jump = None
        self._advance()

    def _target_pos(self) -> tuple[float, float]:
        """Where the ghost's top-left should be now (global, logical px)."""
        left, _right, top = self._anchor
        return left + (self._brain.x or 0.0), top + self._cell - self._h

    def _advance(self) -> None:
        """One step of the clock: the brain, the jump, the window's position, a repaint."""
        if self._anchor is None:
            return
        now = self._now()
        left, right, _top = self._anchor
        changed = self._brain.tick(now, right - left, self._w, self._open)
        x, y = self._target_pos()
        if self._jump:
            fx, fy, start = self._jump
            t = 1.0 if self._motion() == "off" else min(1.0, (now - start) / self.JUMP_MS)
            e = 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2
            x, y = fx + (x - fx) * e, fy + (y - fy) * e - 30 * math.sin(math.pi * t)
            if t >= 1.0:
                self._jump = None
        wx, wy = round(x - self._gx), round(y - self._gy)
        screen = QGuiApplication.screenAt(QPoint(wx, wy + self.height())) or QGuiApplication.primaryScreen()
        if screen is not None:                         # the ghost itself stays on screen; the empty
            wy = max(wy, screen.availableGeometry().top() - round(self._gy))   # headroom may go off it
        if (wx, wy) != (self.x(), self.y()):
            self.move(wx, wy)
        if changed or self._jump or self._brain.action or self._brain.thinking or self._brain.sleeping \
                or self._s["motion"] != "off":
            self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._timer.start(self.TICK_MS)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    # -- colour -----------------------------------------------------------------
    def _target_colors(self) -> tuple:
        return ghost.colors_for(self._s["color"], self._state, theme.current(), self._hover)

    def current_colors(self) -> tuple:
        return self._colors

    def _fade_step(self, v: float) -> None:
        a, b = self._from_colors, self._target_colors()
        mix = [QColor.fromRgbF(*(ca + (cb - ca) * v for ca, cb in zip(x.getRgbF(), y.getRgbF())))
               for x, y in zip(a[:3], b[:3])]
        self._colors = (*mix, b[3])
        self.update()

    def _recolor(self, react: bool) -> None:
        prev = self._state
        self._state = ghost.score_state(self._score) if self._s["score_color"] else "own"
        if react and self._state == prev:
            return                                     # the same score shown again: nothing to do
        self._from_colors = self._colors
        self._fade.stop()
        if self._motion() == "off":
            self._fade_step(1.0)
        else:
            self._fade.start()
        if react and self._state != prev:
            if self._state == "low":
                self.react("freak")
            elif self._state == "high":
                self.react("hop")

    def set_score(self, value: int) -> None:
        """The panel's current score (-1: none). Red below 40, green from 70, else its own colour."""
        self._score = value
        self._recolor(react=True)

    def apply_theme(self) -> None:
        """The theme changed: the "theme" colour follows it."""
        self._from_colors = self._colors
        self._fade_step(1.0)

    # -- moves --------------------------------------------------------------------
    def react(self, name: str) -> None:
        self._brain.react(name, self._now())
        self.update()

    def set_thinking(self, on: bool) -> None:
        self._brain.set_thinking(on)
        self.update()

    def set_held(self, on: bool) -> None:
        """"Ghost only": it stands still while its menu or a card is open."""
        if on != self._brain.held:
            self._brain.hold(on, self._now())
            self._advance()
            self.update()

    def touch(self) -> None:
        self._brain.touch(self._now())

    def hop(self) -> None:
        """A short hop: the score improved, or a suggestion was accepted."""
        if self.isVisible():
            self.react("hop")

    def set_pending(self, pending: bool) -> None:
        """Small speech bubble: the previous sent prompt is waiting for feedback."""
        self._pending = pending
        self._update_tip()

    def set_suggest(self, ready: bool) -> None:
        """Twinkling spark: suggestions for the next prompt are ready."""
        self._suggest = ready
        self._update_tip()

    def _update_tip(self) -> None:
        self.setToolTip(t("bubble_suggest") if self._suggest
                        else t("bubble_pending") if self._pending else "Prompt Buddy")
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        ghost.paint_ghost_window(p, self._brain, self._colors, self._gx, self._gy, self._w, self._h,
                           self._now(), "off" if self._brain.held else self._motion())
        b = self._brain
        if not b.action:                               # a jump takes the whole headroom
            still = b.held or self._motion() == "off"
            ghost.paint_signs(p, self._gx, self._gy, self._cell, self._colors, self._suggest, self._pending,
                              big=still or int(self._now() // ghost.SPARK_MS) % 2 == 0,
                              left=b.thinking or b.sleeping)     # the cloud and the "z"s are on the right

    def enterEvent(self, _event) -> None:
        self._hover = True
        self.touch()
        self._from_colors = self._colors
        self._fade_step(1.0)

    def leaveEvent(self, _event) -> None:
        self._hover = False
        self._from_colors = self._colors
        self._fade_step(1.0)

    def mousePressEvent(self, event) -> None:
        if not self.ghost_rect().adjusted(-2, -2, 2, 2).contains(event.position()):
            event.ignore()                             # the empty part of the window is not the ghost
            return
        self.touch()
        self._on_click()



class SettingsDialog(QDialog):
    """Categories in a sidebar, one page each (like the Claude and ChatGPT settings), one Save."""
    PAGES = ("general", "ghost", "ai", "writing", "vault", "usage")   # stable ids, in sidebar order
    _last_page = "general"                                    # the last page shown in this app run

    def __init__(self, cfg: dict, on_theme=None, on_dark=None) -> None:
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle(t("settings_title"))
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setMinimumSize(680, 460)
        self.resize(760, 520)
        self.theme_combo = QComboBox()
        for theme_id in theme.ORDER:
            self.theme_combo.addItem(t("theme_" + theme_id), theme_id)
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(theme.resolve(cfg.get("panel_theme")))))
        self.theme_combo.setToolTip(t("s_theme_tip"))
        if on_theme:     # live preview; closing without saving restores it (see _open_settings)
            self.theme_combo.currentIndexChanged.connect(
                lambda _i: on_theme(self.theme_combo.currentData()))
        self.theme_combo.currentIndexChanged.connect(lambda _i: self._restyle())
        self.dark = QComboBox()
        self.dark.addItem(t("off"), False)
        self.dark.addItem(t("on"), True)
        self.dark.setCurrentIndex(1 if cfg.get("dark_mode", False) else 0)
        self.dark.setToolTip(t("s_dark_tip"))
        if on_dark:      # live preview, like the theme picker
            self.dark.currentIndexChanged.connect(lambda _i: on_dark(self.dark.currentData()))
        self.dark.currentIndexChanged.connect(lambda _i: self._restyle())
        self._restyle()
        self.ui_lang = QComboBox()
        for code, name in i18n.LANGS.items():
            self.ui_lang.addItem(name, code)
        self.ui_lang.setCurrentIndex(max(0, self.ui_lang.findData(cfg.get("ui_lang", "en"))))
        self.ui_lang.setToolTip(t("ui_lang_tip"))
        self.mode = QComboBox()
        self.mode.addItem(t("s_mode_api"), "api")
        self.mode.addItem(t("s_mode_offline"), "offline")
        self.mode.setCurrentIndex(0 if cfg["mode"] == "api" else 1)
        # AI provider: its key, base URL (OpenAI or compatible) and the model per task
        self._llm_prov = cfg.get("llm_provider", "anthropic")
        if self._llm_prov not in config.PRESETS:
            self._llm_prov = "anthropic"
        self._models_seen: dict[str, dict] = {}   # provider -> models shown, kept while switching
        self.llm = QComboBox()
        self.llm.addItem(t("s_llm_anthropic"), "anthropic")
        self.llm.addItem(t("s_llm_openai"), "openai")
        self.llm.setCurrentIndex(max(0, self.llm.findData(self._llm_prov)))
        self.llm.setToolTip(t("s_llm_tip"))
        self.key = QLineEdit(echoMode=QLineEdit.Password)
        self.base_url = QLineEdit(cfg.get("openai_base_url") or config.DEFAULTS["openai_base_url"])
        self.base_url.setToolTip(t("s_base_url_tip"))
        self.base_url.editingFinished.connect(lambda: self._show_provider())
        self.llm_test = QPushButton(t("s_llm_test"))
        self.llm_status = QLabel("")
        self.llm_status.setWordWrap(True)
        self.llm_test.clicked.connect(self._test_llm)
        self.models: dict[str, QComboBox] = {}
        for k in config.MODEL_KEYS:
            box = QComboBox()
            box.setEditable(True)        # free text: a compatible endpoint has its own model names
            box.setToolTip(t("s_models_tip"))
            self.models[k] = box
        self._fill_models({k: cfg.get(k) or config.PRESETS[self._llm_prov][k] for k in config.MODEL_KEYS})
        self.llm.currentIndexChanged.connect(lambda _i: self._switch_provider(self.llm.currentData()))
        self.vault = QLineEdit(cfg["vault_path"])
        self.glow = QComboBox()
        self.glow.addItem(t("on"), True)
        self.glow.addItem(t("off"), False)
        self.glow.setCurrentIndex(0 if cfg.get("edge_glow", True) else 1)
        self.vault_log = QComboBox()
        self.vault_log.addItem(t("s_vault_log_on", **vault.ui_names(cfg["vault_path"])), True)
        self.vault_log.addItem(t("off"), False)
        self.vault_log.setCurrentIndex(0 if cfg.get("vault_log", True) else 1)
        self.vault_log.setToolTip(t("s_vault_log_tip"))
        self.complete = QComboBox()
        self.complete.addItem(t("s_complete_ai"), "ai")
        self.complete.addItem(t("s_complete_local"), "local")
        self.complete.addItem(t("off"), "off")
        self.complete.setCurrentIndex(max(0, self.complete.findData(cfg.get("complete_mode", "ai"))))
        self.bubble = QComboBox()
        self.bubble.addItem(t("s_bubble_on"), True)
        self.bubble.addItem(t("s_bubble_off"), False)
        self.bubble.setCurrentIndex(0 if cfg.get("suggest_bubble", True) else 1)
        self.spelling = QComboBox()
        self.spelling.addItem(t("on"), True)
        self.spelling.addItem(t("off"), False)
        self.spelling.setCurrentIndex(0 if cfg.get("fix_spelling", True) else 1)
        self.spelling.setToolTip(t("s_spelling_tip"))
        self.next_suggest = QComboBox()
        self.next_suggest.addItem(t("on"), True)
        self.next_suggest.addItem(t("off"), False)
        self.next_suggest.setCurrentIndex(0 if cfg.get("next_suggest", True) else 1)
        self.next_suggest.setToolTip(t("s_next_suggest_tip"))
        self.recommend = QComboBox()
        self.recommend.addItem(t("on"), True)
        self.recommend.addItem(t("off"), False)
        self.recommend.setCurrentIndex(0 if cfg.get("recommend_tools", True) else 1)
        self.recommend.setToolTip(t("s_recommend_tip", **vault.ui_names(cfg["vault_path"])))
        self.auto_keywords = QComboBox()
        self.auto_keywords.addItem(t("on"), True)
        self.auto_keywords.addItem(t("off"), False)
        self.auto_keywords.setCurrentIndex(0 if cfg.get("recommend_auto_keywords", False) else 1)
        self.auto_keywords.setToolTip(t("s_auto_keywords_tip", **vault.ui_names(cfg["vault_path"])))
        # scoring provider: Haiku 4.5 (proven) or Jev (TypeSafe, ~150 ms) or both
        self.provider = QComboBox()
        self.provider.addItem(t("s_prov_haiku"), "haiku")
        self.provider.addItem(t("s_prov_jev"), "jev")
        self.provider.addItem(t("s_prov_cmp"), "osszevetes")
        self.provider.setCurrentIndex(max(0, self.provider.findData(cfg.get("score_provider", "haiku"))))
        self.provider.setToolTip(t("s_prov_tip"))
        self.jev_key = QLineEdit(echoMode=QLineEdit.Password)
        self.jev_key.setPlaceholderText(t("s_key_set") if config.get_typesafe_key() else t("s_jev_ph"))
        self.jev_test = QPushButton(t("s_jev_test"))
        self.jev_status = QLabel("")
        self.jev_test.clicked.connect(self._test_jev)
        self._build_layout()
        self._show_provider()

    # -- layout: sidebar + pages -----------------------------------------------
    def _build_layout(self) -> None:
        # built top-down: every widget gets its Qt parent when it is created or added, so Python
        # never owns a widget the dialog deletes too (built bottom-up it crashed at exit)
        self.forms: dict[str, QFormLayout] = {}
        outer = QHBoxLayout(self)
        self.nav = QListWidget(self, objectName="settingsNav")
        self.nav.setFixedWidth(170)
        outer.addWidget(self.nav)
        right = QVBoxLayout()
        outer.addLayout(right, 1)
        self.pages = QStackedWidget(self)
        right.addWidget(self.pages, 1)
        buttons = QHBoxLayout()
        right.addLayout(buttons)
        buttons.addStretch(1)
        build ={"general": self._page_general, "ghost": self._page_ghost, "ai": self._page_ai,
                 "writing": self._page_writing, "vault": self._page_vault, "usage": self._page_usage}
        for pid in self.PAGES:
            self.nav.addItem(t("s_cat_" + pid))
            area = QScrollArea(self.pages)
            area.setWidgetResizable(True)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setFrameShape(QFrame.NoFrame)
            area.setFocusPolicy(Qt.NoFocus)         # Tab goes to the fields, not to the page itself
            self.pages.addWidget(area)
            inner = QWidget(area, objectName="settingsPage")
            col = QVBoxLayout(inner)
            head = QLabel(t("s_cat_" + pid), inner, objectName="settingsHead")
            font = head.font()
            font.setBold(True)
            font.setPointSizeF(font.pointSizeF() * 1.3)
            head.setFont(font)
            col.addWidget(head)
            form = self.forms[pid] = QFormLayout()
            col.addLayout(form)
            build[pid](form, col)
            col.addStretch(1)
            area.setWidget(inner)
        # narrow window: a row that does not fit puts its field under the label, and the drop-downs
        # may get narrower than their longest item, so nothing is cut off at the right edge
        for form in self.forms.values():
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        for box in self.findChildren(QComboBox):
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(12)
        # the buttons last, so Tab goes sidebar → the page's fields → Cancel → Save
        self.cancel_btn = QPushButton(t("cancel"), self)
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_btn)
        save = QPushButton(t("save"), self)
        save.setAutoDefault(False)              # Enter in a field does not save (it did not before)
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        self._restyle()                         # the sidebar's own look (light mode)
        self.nav.currentRowChanged.connect(self._on_nav)
        start = SettingsDialog._last_page if SettingsDialog._last_page in self.PAGES else "general"
        self.show_page(start)

    def _page_general(self, form: QFormLayout, _col) -> None:
        form.addRow(t("ui_lang"), self.ui_lang)
        form.addRow(t("s_theme"), self.theme_combo)
        self.ghost_only_note = QLabel(t("s_ghost_only_note"), objectName="hint")
        self.ghost_only_note.setWordWrap(True)
        form.addRow(self.ghost_only_note)
        self.chameleon_note = QLabel(t("s_chameleon_note"), objectName="hint")
        self.chameleon_note.setWordWrap(True)
        form.addRow(self.chameleon_note)

        def show_note() -> None:
            self.ghost_only_note.setVisible(self.theme_combo.currentData() == "ghost_only")
            self.chameleon_note.setVisible(self.theme_combo.currentData() == "chameleon")
        self.theme_combo.currentIndexChanged.connect(lambda _i: show_note())
        show_note()
        form.addRow(t("s_dark"), self.dark)
        form.addRow(t("s_glow"), self.glow)
        form.addRow(t("s_bubble"), self.bubble)

    def _page_ghost(self, form: QFormLayout, _col) -> None:
        """The ghost's colour, size, motion, score colour and position, with a live preview."""
        s = ghost.settings_of(self.cfg)
        self.ghost_preview = GhostPreview()
        self.ghost_preview.setToolTip(t("s_ghost_preview_tip"))
        form.addRow(self.ghost_preview)
        tries = QWidget(objectName="ghostTries")
        tl = QHBoxLayout(tries)
        tl.setContentsMargins(0, 0, 0, 0)
        self.ghost_try: dict[str, QPushButton] = {}
        for name in ("hop", "flip", "freak", "think", "walk"):
            b = self.ghost_try[name] = QPushButton(t("s_ghost_try_" + name), tries)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c=False, n=name: self.ghost_preview.play(n))
            tl.addWidget(b)
        tl.addStretch(1)
        form.addRow(tries)
        swatches = QWidget(objectName="ghostSwatches")
        sl = QHBoxLayout(swatches)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(6)
        self.ghost_colors = QButtonGroup(self)
        th = theme.current()
        for cid in ghost.COLOR_IDS:
            b = QToolButton(swatches, objectName="ghostSwatch")
            b.setCheckable(True)
            b.setFixedSize(24, 24)
            b.setProperty("ghost_id", cid)
            b.setToolTip(t("ghost_color_" + cid))
            b.setAccessibleName(t("ghost_color_" + cid))
            fill = ghost.colors_for(cid, "own", th)[0].name()
            if cid == "theme":                         # half the theme's ghost colour, half its glow
                glow = QColor(*th["halo"]).name()
                fill = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0.5 {fill}, stop:0.51 {glow})"
            b.setStyleSheet(f"QToolButton {{ background: {fill}; border: 2px solid rgba(128,128,128,90);"
                            f" border-radius: 12px; }} QToolButton:checked {{ border: 2px solid palette(highlight); }}")
            b.setChecked(cid == s["color"])
            self.ghost_colors.addButton(b)
            sl.addWidget(b)
        sl.addStretch(1)
        form.addRow(t("s_ghost_color"), swatches)
        sizes = QWidget(objectName="ghostSizes")
        zl = QHBoxLayout(sizes)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.setSpacing(0)
        self.ghost_size = QButtonGroup(self)
        for sid in ghost.SIZES:
            b = QPushButton(t("s_size_" + sid), sizes)
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setProperty("ghost_id", sid)
            b.setChecked(sid == s["size"])
            self.ghost_size.addButton(b)
            zl.addWidget(b)
        zl.addStretch(1)
        form.addRow(t("s_ghost_size"), sizes)
        self.ghost_motion = QComboBox()
        for m in ghost.MOTIONS:
            self.ghost_motion.addItem(t("s_motion_" + m), m)
        self.ghost_motion.setCurrentIndex(self.ghost_motion.findData(s["motion"]))
        form.addRow(t("s_ghost_motion"), self.ghost_motion)
        self.ghost_score = QComboBox()
        self.ghost_score.addItem(t("s_ghost_score_on"), True)
        self.ghost_score.addItem(t("s_ghost_score_off"), False)
        self.ghost_score.setCurrentIndex(0 if s["score_color"] else 1)
        self.ghost_score.setToolTip(t("s_ghost_score_tip"))
        form.addRow(t("s_ghost_score"), self.ghost_score)
        self.ghost_corner = QComboBox()
        for c in ghost.CORNERS:
            self.ghost_corner.addItem(t("s_corner_" + c), c)
        self.ghost_corner.setCurrentIndex(self.ghost_corner.findData(s["corner"]))
        form.addRow(t("s_ghost_corner"), self.ghost_corner)
        note = QLabel(t("s_ghost_reduced"), objectName="hint")
        note.setWordWrap(True)
        form.addRow(note)
        self.ghost_colors.buttonClicked.connect(lambda _b: self._ghost_changed())
        self.ghost_size.buttonClicked.connect(lambda _b: self._ghost_changed())
        for box in (self.ghost_motion, self.ghost_score, self.ghost_corner):
            box.currentIndexChanged.connect(lambda _i: self._ghost_changed())
        self._ghost_changed()

    def _ghost_choice(self) -> dict:
        """The Ghost page's choices, in ghost.settings_of form."""
        def pick(group: QButtonGroup) -> str:
            b = group.checkedButton()
            return b.property("ghost_id") if b else ""
        return ghost.settings_of({"ghost_color": pick(self.ghost_colors), "ghost_size": pick(self.ghost_size),
                                  "ghost_motion": self.ghost_motion.currentData(),
                                  "ghost_score_color": self.ghost_score.currentData(),
                                  "ghost_corner": self.ghost_corner.currentData()})

    def _ghost_changed(self) -> None:
        self.ghost_preview.set_settings(self._ghost_choice())

    def _page_ai(self, form: QFormLayout, col: QVBoxLayout) -> None:
        form.addRow(t("s_mode"), self.mode)
        form.addRow(t("s_llm"), self.llm)
        form.addRow(t("s_key"), self.key)
        form.addRow(t("s_base_url"), self.base_url)
        form.addRow(self.llm_test, self.llm_status)
        note = QLabel(t("s_key_note"))
        note.setWordWrap(True)
        form.addRow(note)
        # rarely needed: the model per task and the scoring provider (Jev)
        self.advanced_btn = QToolButton()
        self.advanced_btn.setCheckable(True)
        self.advanced_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.advanced = QWidget()
        adv = self.forms["advanced"] = QFormLayout(self.advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        models_head = QLabel(t("s_models"))
        models_head.setToolTip(t("s_models_tip"))
        adv.addRow(models_head)
        for k in config.MODEL_KEYS:
            adv.addRow(t("s_m_" + k.removesuffix("_model")), self.models[k])
        adv.addRow(t("s_provider"), self.provider)
        adv.addRow(t("s_jev_key"), self.jev_key)
        adv.addRow(self.jev_test, self.jev_status)
        col.addWidget(self.advanced_btn)
        col.addWidget(self.advanced)
        self.advanced_btn.toggled.connect(self._toggle_advanced)
        self._toggle_advanced(False)

    def _page_writing(self, form: QFormLayout, _col) -> None:
        form.addRow(t("s_complete"), self.complete)
        form.addRow(t("s_next_suggest"), self.next_suggest)
        form.addRow(t("s_spelling"), self.spelling)
        form.addRow(t("s_recommend"), self.recommend)
        form.addRow(t("s_auto_keywords"), self.auto_keywords)

    def _page_vault(self, form: QFormLayout, _col) -> None:
        form.addRow(t("s_vault"), self.vault)
        form.addRow(t("s_vault_log"), self.vault_log)
        # the user's own folders Prompt Buddy may read for context (none by default)
        self.read_folders = QListWidget(objectName="readFolders")
        self.read_folders.setToolTip(t("s_read_folders_tip"))
        self.read_folders.setFixedHeight(self.read_folders.fontMetrics().height() * 6 + 14)
        self._fill_read_folders()
        self.vault.editingFinished.connect(self._fill_read_folders)
        head = QLabel(t("s_read_folders"))
        head.setToolTip(t("s_read_folders_tip"))
        form.addRow(head)
        form.addRow(self.read_folders)
        self.vault_finder = QComboBox()
        self.vault_finder.addItem(t("finder_local"), "local")
        self.vault_finder.addItem(t("finder_ai"), "ai")
        self.vault_finder.setCurrentIndex(1 if vault_reader.finder(self.cfg) == "ai" else 0)
        self.vault_finder.setToolTip(t("s_vault_finder_tip"))
        form.addRow(t("s_vault_finder"), self.vault_finder)
        open_log = QPushButton(t("s_open_log"))
        open_log.clicked.connect(self._open_log)
        form.addRow(open_log)

    def _page_usage(self, form: QFormLayout, _col) -> None:
        form.addRow(t("s_log"), self._stats_label())
        form.addRow(t("s_usage"), self._usage_label())

    def _fill_read_folders(self) -> None:
        """The top-level folders of the vault shown in the path field; the saved ones ticked (a
        saved folder that no longer exists is not listed, so the next save drops it)."""
        ticked = set(vault_reader.folders_of(self.cfg))
        if self.read_folders.count():                 # keep what the user ticked in this dialog
            ticked = {self.read_folders.item(i).text() for i in range(self.read_folders.count())
                      if self.read_folders.item(i).checkState() == Qt.Checked}
        self.read_folders.clear()
        for name in vault_reader.readable_folders(self.vault.text().strip()):
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if name in ticked else Qt.Unchecked)
            self.read_folders.addItem(item)

    def _toggle_advanced(self, on: bool) -> None:
        self.advanced.setVisible(on)
        self.advanced_btn.setText(("\u25be " if on else "\u25b8 ") + t("s_advanced"))

    def _on_nav(self, row: int) -> None:
        if 0 <= row < len(self.PAGES):
            self.pages.setCurrentIndex(row)
            SettingsDialog._last_page = self.PAGES[row]

    def show_page(self, page_id: str) -> None:
        self.nav.setCurrentRow(self.PAGES.index(page_id))

    def current_page(self) -> str:
        return self.PAGES[self.pages.currentIndex()]

    def page_widget(self, page_id: str) -> QWidget:
        """The page's inner widget (inside its scroll area)."""
        return self.pages.widget(self.PAGES.index(page_id)).widget()

    def _reveal(self, w: QWidget) -> None:
        """A save error: show the page that holds `w` (opening Advanced if it is there)."""
        pid = self._page_of(w)
        if not pid:
            return
        if self.advanced.isAncestorOf(w):
            self.advanced_btn.setChecked(True)
        self.show_page(pid)
        self.pages.currentWidget().ensureWidgetVisible(w)

    def _page_of(self, w: QWidget) -> str:
        """The id of the page that holds `w` (a widget in Advanced belongs to the AI page)."""
        for pid in self.PAGES:
            page = self.page_widget(pid)
            if page is w or page.isAncestorOf(w):
                return pid
        return ""

    # -- AI provider and models ------------------------------------------------
    MODEL_CHOICES = {
        "anthropic": ("claude-haiku-4-5", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"),
        "openai": ("gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.2-astra"),
    }

    def _fill_models(self, chosen: dict) -> None:
        """The provider's recommended models in every task box, `chosen` selected (or typed)."""
        for k, box in self.models.items():
            box.blockSignals(True)
            box.clear()
            for m in self.MODEL_CHOICES[self._llm_prov]:
                price = usage.price_of(m)
                box.addItem(m)
                if price:
                    box.setItemData(box.count() - 1, t("s_model_price", inp=price[0], out=price[1]),
                                    Qt.ToolTipRole)
            box.setEditText(chosen.get(k) or config.PRESETS[self._llm_prov][k])
            box.blockSignals(False)

    def _shown_models(self) -> dict:
        return {k: box.currentText().strip() or config.PRESETS[self._llm_prov][k]
                for k, box in self.models.items()}

    def _switch_provider(self, provider: str) -> None:
        """Keeps what was shown for the old provider and loads the new one's models: the ones
        shown earlier in this dialog, else the saved ones, else the recommended presets."""
        if provider == self._llm_prov or provider not in config.PRESETS:
            return
        self._models_seen[self._llm_prov] = self._shown_models()
        self._llm_prov = provider
        saved = (self.cfg.get("provider_models") or {}).get(provider)
        if not saved and self.cfg.get("llm_provider", "anthropic") == provider:
            saved = {k: self.cfg.get(k) for k in config.MODEL_KEYS}
        self._fill_models(self._models_seen.get(provider) or saved or config.PRESETS[provider])
        self.key.clear()
        self.llm_status.setText("")
        self._show_provider()

    def _base_url(self) -> str | None:
        """The base URL shown (OpenAI only): a key belongs to the host of this URL."""
        if self._llm_prov != "openai":
            return None
        return self.base_url.text().strip() or config.DEFAULTS["openai_base_url"]

    def _show_provider(self) -> None:
        openai = self._llm_prov == "openai"
        has_key = bool(config.get_api_key(self._llm_prov, self._base_url()))
        self.key.setPlaceholderText(t("s_key_set") if has_key else ("sk-…" if openai else "sk-ant-…"))
        self.forms["ai"].setRowVisible(self.base_url, openai)

    def _needs_key(self) -> bool:
        """OpenAI's own endpoint and Anthropic need a key; a local compatible endpoint may not."""
        if self._llm_prov == "anthropic":
            return True
        return providers._is_openai(self.base_url.text().strip() or config.DEFAULTS["openai_base_url"])

    def _test_llm(self) -> None:
        """Key and connection test with the scoring model shown; a typed key is tried without
        being saved (nothing is stored before Save)."""
        typed = self.key.text().strip() or None
        self.llm_status.setText(t("s_testing"))
        QApplication.processEvents()
        cfg = {**self.cfg, **self._shown_models()}
        base = self.base_url.text().strip() or None if self._llm_prov == "openai" else None
        try:
            ok, msg = providers.ping(self._llm_prov, cfg, key=typed, base_url=base)
        except Exception as exc:          # noqa: BLE001 - the dialog must not crash
            ok, msg = False, t("s_failed", err=exc)
        self.llm_status.setStyleSheet(f"color: {GREEN if ok else RED};")
        self.llm_status.setText(("✓ " if ok else "⚠ ") + msg)

    def _restyle(self) -> None:
        dark = theme.is_dark()
        self.setStyleSheet(theme.dialog_sheet(theme.current()) if dark else "")
        if hasattr(self, "nav"):                # light mode: system look, but a spaced-out sidebar
            self.nav.setStyleSheet("" if dark else theme.settings_nav_sheet(theme.current()))

    @staticmethod
    def _stats_label() -> QLabel:
        try:
            st = journal.stats()
        except OSError as exc:
            return QLabel(t("s_unreadable", err=exc))
        fb = st["feedback"]
        lines = [t("s_stats_prompts", n=st["prompts"], sent=st["sent"]),
                 t("s_stats_rewrites", n=st["rewrites"], acc=st["accepted"])]
        if st["avg_gain"] is not None:
            lines.append(t("s_stats_gain", gain=st["avg_gain"]))
        if fb:
            lines.append(t("s_stats_fb", items=", ".join(
                f"{t('rate_' + k)} {v}" for k, v in fb.items() if k in journal.RATINGS)))
        if st["top_skipped"]:
            lines.append(t("s_stats_skipped",
                           items=", ".join(f"{k} ({v}×)" for k, v in st["top_skipped"])))
        lab = QLabel("\n".join(lines))
        lab.setWordWrap(True)
        return lab

    @staticmethod
    def _usage_label() -> QLabel:
        """API usage per call type over the last 30 days (usage.py's log)."""
        s = usage.summary(30)
        if not s["kinds"]:
            lines = [t("s_usage_none")]
        else:
            lines = []
            for k, v in s["kinds"].items():
                label = t("u_" + k)
                lines.append(t("s_usage_line", kind=k if label == "u_" + k else label,
                               calls=v["calls"],
                               tok=v["in"] + v["cache_write"] + v["cache_read"] + v["out"],
                               usd=f"{v['cost_usd']:.3f}"))
            lines.append(t("s_usage_total", calls=s["total"]["calls"],
                           usd=f"{s['total']['cost_usd']:.3f}"))
            if s["total"]["unpriced"]:
                lines.append(t("s_usage_unpriced", n=s["total"]["unpriced"]))
        lab = QLabel("\n".join(lines))
        lab.setWordWrap(True)
        lab.setToolTip(t("s_usage_tip"))
        return lab

    @staticmethod
    def _open_log() -> None:
        journal.LOG_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(journal.LOG_DIR)

    def _test_jev(self) -> None:
        """Key and connection test. Also tries a key that is not saved yet (uses the entered one
        temporarily, without saving it)."""
        typed = self.jev_key.text().strip()
        self.jev_status.setText(t("s_testing"))
        QApplication.processEvents()
        saved_key = config.get_typesafe_key()
        try:
            if typed:
                config.set_typesafe_key(typed)       # the client reads from the store; restored on error
            jev_client.reset_breaker()
            ok, msg = jev_client.ping()
        except Exception as exc:
            ok, msg = False, t("s_failed", err=exc)
        finally:
            if typed and not ok:
                try:
                    config.set_typesafe_key(saved_key or "")
                except Exception:
                    pass
        self.jev_status.setStyleSheet(f"color: {GREEN if ok else RED};")
        self.jev_status.setText(("✓ " if ok else "⚠ ") + msg)
        if ok and typed:
            self.jev_key.clear()
            self.jev_key.setPlaceholderText(t("s_key_set"))

    def _save(self) -> None:
        self.cfg["score_provider"] = self.provider.currentData()
        if self.jev_key.text().strip():
            try:
                config.set_typesafe_key(self.jev_key.text().strip())
            except Exception as exc:
                self.jev_key.setText("")
                self.jev_key.setPlaceholderText(t("s_key_save_failed", err=exc))
                self._reveal(self.jev_key)
                return
        elif self.cfg["score_provider"] != "haiku" and not config.get_typesafe_key():
            self.jev_status.setStyleSheet(f"color: {RED};")
            self.jev_status.setText(t("s_jev_needs_key"))
            self._reveal(self.jev_status)
            return
        prov = self._llm_prov
        typed_key = self.key.text().strip()
        # a new provider without its key would only produce errors; Claude keeps the old rule
        # (Save worked without a key before, e.g. to set the key later or to stay offline)
        if (prov != "anthropic" and self.mode.currentData() == "api" and not typed_key
                and self._needs_key() and not config.get_api_key(prov, self._base_url())):
            self.llm_status.setStyleSheet(f"color: {RED};")
            self.llm_status.setText(t("s_llm_needs_key"))
            self._reveal(self.llm_status)
            return
        shown = self._shown_models()
        self.cfg["llm_provider"] = prov
        if prov == "openai":
            self.cfg["openai_base_url"] = self.base_url.text().strip() or config.DEFAULTS["openai_base_url"]
        self.cfg.update(shown)
        # every set shown in this dialog is kept (switching to OpenAI and back keeps the Claude models)
        self.cfg["provider_models"] = {**(self.cfg.get("provider_models") or {}), **self._models_seen,
                                       prov: shown}
        self.cfg["mode"] = self.mode.currentData()
        self.cfg["ui_lang"] = self.ui_lang.currentData()
        self.cfg["panel_theme"] = self.theme_combo.currentData()
        self.cfg["dark_mode"] = self.dark.currentData()
        self.cfg["vault_path"] = self.vault.text().strip()
        self.cfg["edge_glow"] = self.glow.currentData()
        self.cfg["vault_log"] = self.vault_log.currentData()
        self.cfg["complete_mode"] = self.complete.currentData()
        self.cfg["suggest_bubble"] = self.bubble.currentData()
        g = self._ghost_choice()
        self.cfg.update({"ghost_color": g["color"], "ghost_size": g["size"], "ghost_motion": g["motion"],
                         "ghost_score_color": g["score_color"], "ghost_corner": g["corner"]})
        self.cfg["fix_spelling"] = self.spelling.currentData()
        self.cfg["recommend_tools"] = self.recommend.currentData()
        self.cfg["next_suggest"] = self.next_suggest.currentData()
        self.cfg["vault_read_folders"] = sorted(
            self.read_folders.item(i).text() for i in range(self.read_folders.count())
            if self.read_folders.item(i).checkState() == Qt.Checked)
        self.cfg["vault_finder"] = self.vault_finder.currentData()
        turned_on = self.auto_keywords.currentData() and not self.cfg.get("recommend_auto_keywords")
        self.cfg["recommend_auto_keywords"] = self.auto_keywords.currentData()
        config.save(self.cfg)
        if typed_key:
            try:
                config.set_api_key(typed_key, prov, self._base_url())
            except Exception as exc:
                self.key.setText("")
                self.key.setPlaceholderText(t("s_key_save_failed", err=exc))
                self._reveal(self.key)
                return
        if turned_on:              # once when turned on, not only at the next startup; after saving,
            start_tool_keywords(self.cfg)   # so the run reads the new provider, URL and key
        try:
            vault.ensure(self.cfg["vault_path"])
        except OSError as exc:
            self.vault.setStyleSheet("border: 1px solid #ff7b7b;")
            self.vault.setToolTip(t("s_vault_missing", err=exc))
            self._reveal(self.vault)
            return
        self.accept()


# "Chameleon": with Ctrl these stay in our editor; every other shortcut is the app's
COVER_CTRL_KEYS = frozenset({
    Qt.Key_A, Qt.Key_C, Qt.Key_V, Qt.Key_X, Qt.Key_Y, Qt.Key_Z, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space,
    Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End, Qt.Key_Insert})


class GhostTextEdit(QPlainTextEdit):
    """Text box with a faint "ghost" continuation after the cursor (predictive text).

    The ghost is drawn text only, not part of the document; it shows only when the cursor
    is at the end of the text. The first line continues after the cursor, the rest below it.
    """

    ghost_changed = Signal()     # the panel then re-measures the box (the ghost must fit too)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._ghost = ""
        self.tooltip_for = None    # position -> tooltip text (highlighted suggestion), set by the panel

    def viewportEvent(self, event) -> bool:
        # hovering over a highlighted suggestion: the suggested replacement as a tooltip (if the bubble is off)
        if event.type() == QEvent.ToolTip and self.tooltip_for:
            tip = self.tooltip_for(self.cursorForPosition(event.pos()).position())
            if tip:
                QToolTip.showText(event.globalPos(), tip, self.viewport())
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)

    def ghost(self) -> str:
        return self._ghost

    def set_ghost(self, text: str) -> None:
        if text != self._ghost:
            self._ghost = text
            self.viewport().update()
            self.ghost_changed.emit()

    def _split_ghost(self, cursor_left: int) -> tuple[str, str, int, int]:
        """(first line, rest, left edge, right edge): the first line gets as many words as fit
        after the cursor; the rest goes below, wrapped."""
        fm = self.fontMetrics()
        left = int(self.contentOffset().x() + self.document().documentMargin())
        right = self.viewport().width() - 4
        words = re.split(r"(\s+)", self._ghost)
        first, used = "", cursor_left
        for i, w in enumerate(words):
            if used + fm.horizontalAdvance(w) > right and first:
                return first, "".join(words[i:]).lstrip(), left, right
            first += w
            used += fm.horizontalAdvance(w)
        return first, "", left, right

    def ghost_extra_lines(self) -> int:
        """How many lines the ghost extends below the text's last line (to grow the box so the
        whole suggestion is readable)."""
        if not self._ghost:
            return 0
        end = QTextCursor(self.document())
        end.movePosition(QTextCursor.End)
        _first, rest, left, right = self._split_ghost(self.cursorRect(end).left())
        if not rest or right <= left:
            return 0
        fm = self.fontMetrics()
        h = fm.boundingRect(QRect(0, 0, right - left, 100000), Qt.TextWordWrap, rest).height()
        return max(1, math.ceil(h / fm.lineSpacing()))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        cur = self.textCursor()
        if not self._ghost or not cur.atEnd() or cur.hasSelection():
            return
        p = QPainter(self.viewport())
        p.setFont(self.font())
        p.setPen(QColor(*theme.current()["ghost_text"]))
        fm = self.fontMetrics()
        r = self.cursorRect(cur)
        first, rest, left, right = self._split_ghost(r.left())
        p.drawText(r.left(), r.top() + fm.ascent(), first)
        if rest:
            p.drawText(QRectF(left, r.bottom(), right - left, self.viewport().height()),
                       Qt.TextWordWrap, rest)


class InputPanel(QWidget):
    """Two tabs: Assistant (input box, questions, score, improved prompt) and Saved prompts.

    Ctrl+Enter: send; Esc: only paste into Claude's input box.
    """

    resized = Signal()
    saved_prompt = Signal(object)   # Path
    feedback_pending = Signal(bool)
    language_changed = Signal()     # the interface language changed (⚙): orb and tray are updated too
    theme_changed = Signal()        # new theme (⚙): the orb, the edge and the notification are updated too
    level_changed = Signal(float)   # brightness from the score (0–1) for the edge glow
    cheer = Signal()                # the score improved or a suggestion was accepted: the ghost hops
    sent = Signal(str)              # a prompt was sent (next-prompt suggestions: not an answer yet)
    score_value = Signal(int)       # the score shown (-1: none): the ghost's colour follows it
    thinking = Signal(bool)         # a scoring call is running: the ghost's thought cloud
    empty_submit = Signal()         # Ctrl+Enter / Esc on an empty box: the ghost freaks out
    visible_changed = Signal(bool)  # the panel was shown or hidden: the ghost moves box ↔ card
    replace_field = Signal(object)  # "Ghost only": a change for the app's own field (fieldreader.Replace)
    want_card = Signal()            # "Ghost only": show the card above the ghost
    notice = Signal(str)            # "Ghost only": a message while no card is open
    pass_key = Signal(object, str)  # "Chameleon": a key for the app's own field (virtual keys, character)
    settings_saved = Signal()       # the ⚙ window closed (next-prompt suggestions: switch, key)

    def __init__(self, deliver, cfg: dict) -> None:
        super().__init__()
        self._deliver, self.cfg = deliver, cfg
        self._suggestions: list[dict] = []     # next-prompt suggestions: {"text", "score"}
        self._session: dict | None = None      # the log's current session
        self._delivering: tuple[str, bool, bool] | None = None   # (text, send, from saved)
        self._analyzed_text = ""
        self._pending: dict | None = None       # sent session waiting for feedback
        self._seq = 0
        self._workers: set[Worker] = set()
        self._scoring = 0                      # scoring calls in flight (the ghost's thought cloud)
        self._suppress = False
        # question state: {"id","question","options","multi","why","sel","own","mindegy"}
        self._qs: list[dict] = []
        self._filled: list[dict] = []        # filled from the context: {"question","answer","source","on"}
        self._sent_answered: list[str] = []
        self._project = ""                     # the active Claude project (from the title bar)
        self._improved = ""
        self._scores: dict | None = None   # score of the text in the editor
        self._after: dict | None = None    # score of the improved prompt (while previewing)
        self._settings: SettingsDialog | None = None
        self._edits: list[dict] = []           # automatic fixes (analyzer.autofix) + "cur"
        self._edits_level = 0
        self._active = 0                       # index of the active (strongly highlighted) suggestion
        self._t0 = 0.0                         # start of the current analysis (for latency measurement)
        self._modes = modes.load(cfg["vault_path"])
        # predictive text: local vocabulary (built in the background) + AI continuation after a short pause
        self.learner = Learner()               # learned from the log: what to show and what not
        self.learner.refresh()
        self.vocab = completer.PhraseModel()   # personal n-gram (word and phrase completion)
        self._ghost_source = "local"
        self._exit_flushed = False             # whether the save on quit has already run
        self._lang = ""                        # the prompt's detected language (lang.detect)
        self._target = ""                      # which surface we are over (tracker Target.name)
        self._mode_src = "user"                # where the mode came from: "user" | "project" | "target"
        self._auto_mode = False                # the program switches the mode (not remembered as a manual choice)
        self._guided = False                   # guided card (the theme decides, _apply_card_layout)
        self._tab = 0                          # 0: assistant, 1: saved prompts
        self._busy = False                     # guided card: analysis running
        self._score_open = False               # guided card: the bars are expanded
        self._guide_key: tuple | None = None   # the step drawn (re-measured only on change)
        # "Ghost only": the hidden editor mirrors the app's own field (set_field)
        self._discreet = ""                    # theme.discreet() of the layout in use
        self._aside = True                     # "Chameleon": the cover is not in use, as in "Ghost only"
        self.cover_win = chameleon.CoverWindow()
        self._cover_room = 10000               # how high the cover's text may be below the screen's top
        self.cover_tip: SuggestionBubble | None = None
        self._handing = 0.0                    # until then characters go on to the app, after a "/" or "@"
        self._view = ""                        # the open card: one of VIEWS ("" = none)
        self._field_key = ""                   # which window's field the mirror shows
        self._asked = False                    # the menu was opened for this text: the expensive round may run
        self._applying = None                  # what to do once the running change is in the field
        self._to_append: list[str] = []        # answer sentences waiting for their turn
        self._stash = ""                       # the editor's own draft while the mirror uses the editor
        self._improved_for = ""                # the text the finished rewrite belongs to
        self._gone: dict | None = None         # the text that left the field: sent or deleted?
        self._gone_timer = QTimer(self, singleShot=True)
        self._gone_timer.timeout.connect(lambda: self._settle_gone(sent=False))
        self._draft: list[str] = []            # multiple-choice question: the selection before Done
        self._answer_jobs: list[dict] = []     # answers being turned into sentences
        threading.Thread(target=self.vocab.build, args=(cfg["vault_path"],), daemon=True).start()
        self._cseq = 0                         # the completion's own sequence number (drop stale ones)
        self._ghost_base = ""                  # the text the ghost belongs to
        self._last_tab = 0.0                   # time of the previous Tab (to detect a double Tab)
        self.ctimer = QTimer(self, singleShot=True)
        self.ctimer.timeout.connect(self._start_completion)
        # expensive round (questions + fixes): own timer, sequence number and busy flag
        self.deep_timer = QTimer(self, singleShot=True)
        self.deep_timer.setInterval(DEEP_PAUSE_MS)
        self.deep_timer.timeout.connect(self._maybe_deep)
        self._deep_text = ""                    # text of the last expensive round
        self._deep_analyzed = ""                # the same for the log (the questions belong to it)
        self._deep_seq = 0
        self._deep_busy = 0                    # number of expensive calls running
        self._deep_pending = False             # changed while running: one catch-up round at the end
        self._deep_force = False
        self._deep_requested = False           # the next round runs even if requested (mode change, answer sentence)
        self._score_ms: int | None = None      # the expensive round may also finish before scoring
        self._deep_t0 = 0.0                    # start of the expensive round (for latency)

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        theme.set_current(cfg.get("panel_theme"))
        theme.set_dark(cfg.get("dark_mode", False))
        self.setStyleSheet(theme.style_sheet(theme.current()))
        card = self.card = CardFrame(objectName="card")
        self._card_glow = glow_effect(28, theme.current()["glow_min"])
        card.setGraphicsEffect(self._card_glow)
        self._glow_alpha = theme.current()["glow_min"]
        outer = self.outer = QVBoxLayout(self)
        outer.setContentsMargins(PANEL_PAD, PANEL_PAD, PANEL_PAD, PANEL_PAD)
        # the Talking ghost's bubble starts above the card, next to the ghost
        self.speech_row = QWidget()
        sr = QHBoxLayout(self.speech_row)
        sr.setContentsMargins(46, 0, 8, 0)
        self.speech = SpeechBubble()
        sr.addWidget(self.speech, 0)
        sr.addStretch(1)
        self.speech_row.hide()
        outer.addWidget(self.speech_row)
        outer.addWidget(card)
        # Like Claude's box: text on top, button row at the bottom. Everything that
        # comes on top of that (questions, score, diff) goes ABOVE the text, so the
        # card grows upwards and its bottom always covers Claude's box exactly.
        lay = self.card_lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 12, 8)
        lay.setSpacing(6)

        # guided card header: ghost, mode, score, more actions
        self.head = QWidget()
        hl = self.head_lay = QHBoxLayout(self.head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        self.head_mark = GhostMark(24)
        hl.addWidget(self.head_mark)
        hl.addStretch(1)
        self.back_btn = QPushButton(objectName="tab", focusPolicy=Qt.NoFocus)
        self.back_btn.clicked.connect(lambda: self._show_tab(0))
        hl.addWidget(self.back_btn)
        self.score_chip = ScoreChip()
        self.score_chip.clicked.connect(self._toggle_score)
        hl.addWidget(self.score_chip)
        self.more_btn = QPushButton("⋯", objectName="more", focusPolicy=Qt.NoFocus)
        self.more_btn.clicked.connect(self._open_more)
        hl.addWidget(self.more_btn)
        self.head.hide()
        lay.addWidget(self.head)
        self.perch = GhostMark(PERCH_SIZE, self)    # the Talking ghost sits on top of the card
        self.perch.hide()
        self.cheer.connect(self.head_mark.hop)
        self.cheer.connect(self.perch.hop)

        # the card's content; in Dawn frame this is the white sheet inside the frame
        self.inset = QFrame(objectName="inset")
        inset = self.inset_lay = QVBoxLayout(self.inset)
        inset.setContentsMargins(0, 0, 0, 0)
        inset.setSpacing(6)
        lay.addWidget(self.inset)

        # feedback on Claude's answer to the previous sent prompt
        self.fb_bar = QWidget()
        fb = QVBoxLayout(self.fb_bar)
        fb.setContentsMargins(0, 0, 0, 4)
        fb.setSpacing(4)
        self.fb_label = QLabel(objectName="q")
        self.fb_label.setWordWrap(True)
        fb.addWidget(self.fb_label)
        fb_btns = QWidget()
        fbl = FlowLayout(fb_btns, spacing=5)
        self.rate_btns: dict[str, QPushButton] = {}
        for key in journal.RATINGS:
            b = self.rate_btns[key] = QPushButton()
            b.clicked.connect(lambda _=False, k=key: self._rate(k))
            fbl.addWidget(b)
        skip = self.fb_skip = QPushButton()
        skip.clicked.connect(lambda: self._rate(None))
        fbl.addWidget(skip)
        fb.addWidget(fb_btns)
        fb.addWidget(QFrame(objectName="sep"))
        self.fb_bar.hide()
        inset.addWidget(self.fb_bar)

        self.status = QLabel(objectName="hint")
        self.status.setWordWrap(True)
        self.status.hide()
        inset.addWidget(self.status)
        # which of the user's vault notes the calls got (titles in the tooltip)
        self.notes_mark = QLabel(objectName="notesMark")
        self.notes_mark.hide()
        inset.addWidget(self.notes_mark)
        self._picker = vault_reader.Picker()
        self._vb_key: tuple = ()
        self._vb = ""
        self._notes_gen = 0                    # the prompt session of the notes: a late AI pick is dropped
        self._pick_workers: set[Worker] = set()

        # page 1: assistant
        self.page_help = QWidget()
        ph = QVBoxLayout(self.page_help)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.setSpacing(6)
        self.edit = GhostTextEdit()
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self._on_text)
        self.edit.textChanged.connect(self._complete_on_text)
        self.edit.tooltip_for = self._edit_tooltip
        self.edit.cursorPositionChanged.connect(self._cursor_moved)
        self.edit.verticalScrollBar().valueChanged.connect(lambda _v: self._place_tip())

        # the questions sit behind a collapsible row by default; in the default state only the
        # scores and the suggestions are visible
        self.q_toggle = QPushButton(objectName="tab", checkable=True)
        self.q_toggle.setChecked(bool(cfg.get("questions_open", False)))
        self.q_toggle.toggled.connect(self._toggle_questions)
        self.q_toggle.hide()
        ph.addWidget(self.q_toggle, 0, Qt.AlignLeft)
        self._new_q = 0                        # number of new questions in the last analysis

        self.questions = QWidget()
        self.q_lay = QVBoxLayout(self.questions)
        self.q_lay.setContentsMargins(0, 0, 0, 0)
        self.q_lay.setSpacing(12)
        self.questions.hide()
        ph.addWidget(self.questions)

        self.score_view = ScoreView()
        self.score_view.level_changed.connect(self._score_level)
        self.score_view.improved.connect(self.cheer)
        self.score_view.shown_changed.connect(self.score_chip.set_value)
        self.score_view.hide()
        ph.addWidget(self.score_view)

        self.preview = QTextBrowser()
        self.preview.setMinimumHeight(60)
        self.preview.hide()
        ph.addWidget(self.preview)
        self.pv_row = QWidget()
        pv = QHBoxLayout(self.pv_row)
        pv.setContentsMargins(0, 0, 0, 0)
        use = self.use_btn = QPushButton(objectName="primary")
        use.clicked.connect(self._use_improved)
        keep = self.keep_btn = QPushButton()
        keep.clicked.connect(self._reject_improved)
        pv.addWidget(use)
        pv.addWidget(keep)
        pv.addStretch()
        self.pv_row.hide()
        ph.addWidget(self.pv_row)

        self.fix_list = FixList()              # "Ghost only": the suggestions as a list
        self.fix_list.accepted.connect(
            lambda i: self._accept_edit(self._edits[i]) if i < len(self._edits) else None)
        self.fix_list.rejected.connect(
            lambda i: self._reject_edit(self._edits[i]) if i < len(self._edits) else None)
        self.fix_list.hide()
        ph.addWidget(self.fix_list)
        self.answers_btn = QPushButton(objectName="primary")
        self.answers_btn.clicked.connect(self._add_answers)
        self.answers_btn.hide()
        ph.addWidget(self.answers_btn, 0, Qt.AlignLeft)

        # next-prompt suggestions: above the empty editor (Tab: the first, Alt+1…3: the chosen one)
        self.sugg_box = QWidget(objectName="suggBox")
        sb = QVBoxLayout(self.sugg_box)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.setSpacing(2)
        self.sugg_rows: list[QLabel] = []
        for i in range(nextprompt.MAX_ITEMS):
            row = QLabel(objectName="suggRow")
            row.setWordWrap(True)
            row.setCursor(Qt.PointingHandCursor)
            row.mousePressEvent = lambda _e, i=i: self._accept_suggestion(i)
            sb.addWidget(row)
            self.sugg_rows.append(row)
        self.sugg_hint = QLabel(objectName="sugg_hint")
        sb.addWidget(self.sugg_hint)
        self.sugg_box.hide()
        ph.addWidget(self.sugg_box)

        ph.addWidget(self.edit)
        # skill / agent / command suggestions: one line under the box (Ctrl+Space: insert, Ctrl+Shift+Space: dismiss)
        self._rec: recommender.Recommendation | None = None
        self._rec_skip: set[str] = set()       # items dismissed / already inserted for this prompt
        self._rec_done = False                 # a suggestion was already accepted for this prompt
        self.rec_line = QLabel(objectName="toolRec")
        self.rec_line.setWordWrap(True)
        self.rec_line.hide()
        ph.addWidget(self.rec_line)
        self.edit.ghost_changed.connect(self._update_rec_active)
        self.edit.cursorPositionChanged.connect(self._update_rec_active)
        inset.addWidget(self.page_help)
        # the suggestion bubble floats inside the card, under the active highlight (not a layout item)
        self.tip = SuggestionBubble(self.card, self._accept_active, self._reject_active)

        # guided card: the next step under the text (Talking ghost: in the bubble)
        self.guide = GuideBar()
        self.guide.accepted.connect(self._guide_accept)
        self.guide.rejected.connect(self._guide_reject)
        self.guide.picked.connect(self._guide_pick)
        self.guide.typed.connect(self._guide_typed)
        self.guide.finished.connect(self._guide_finish)
        self.guide.hide()
        self.guide_timer = QTimer(self, singleShot=True)
        self.guide_timer.timeout.connect(self._render_guide)

        # page 2: saved prompts
        self.page_saved = QWidget()
        ps = QVBoxLayout(self.page_saved)
        ps.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.textChanged.connect(self._fill_saved)
        self.saved_list = QListWidget()
        self.saved_list.setFixedHeight(230)
        self.saved_list.itemClicked.connect(self._load_saved)
        self.saved_list.itemDoubleClicked.connect(self._paste_saved)
        ps.addWidget(self.search)
        ps.addWidget(self.saved_list)
        self.page_saved.hide()
        inset.insertWidget(1, self.page_saved)
        inset.addWidget(self.guide)

        # bottom button row (in place of Claude's + / microphone row)
        self.bottom = QWidget()
        bottom = self.bottom_lay = QHBoxLayout(self.bottom)
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(6)
        self.help_actions = QWidget()
        ha = self.actions_lay = QHBoxLayout(self.help_actions)
        ha.setContentsMargins(0, 0, 0, 0)
        ha.setSpacing(6)
        self.rewrite_btn = QPushButton(objectName="primary")
        self.rewrite_btn.clicked.connect(self._start_rewrite)
        save_btn = self.save_btn = QPushButton()
        save_btn.clicked.connect(self._save_prompt)
        ha.addWidget(self.rewrite_btn)
        ha.addWidget(save_btn)
        self.proj_btn = QPushButton(objectName="tab")
        self.proj_btn.clicked.connect(self._open_project_card)
        self.proj_btn.hide()
        ha.addWidget(self.proj_btn)
        self.tab_help = QPushButton(objectName="tab", checkable=True)
        self.tab_help.setChecked(True)
        self.tab_saved = QPushButton(objectName="tab", checkable=True)
        self.tab_help.clicked.connect(lambda: self._show_tab(0))
        self.tab_saved.clicked.connect(lambda: self._show_tab(1))
        self.rerun_btn = QPushButton("↻", objectName="tab")
        self.rerun_btn.clicked.connect(self._manual_rerun)
        gear = self.gear = QPushButton("⚙", objectName="tab")
        gear.clicked.connect(self._open_settings)

        # mode (task-specific use) and the automatic fix level
        self.mode_combo = QComboBox(objectName="modeChip")
        # short in the button row, the full name in the drop-down list
        self.mode_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mode_combo.setMinimumContentsLength(11)
        self.mode_combo.view().setMinimumWidth(260)
        self._fill_modes()
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.level_combo = QComboBox()
        for lvl in analyzer.LEVELS:
            self.level_combo.addItem("", lvl)      # the label comes from retranslate
        self.level_combo.setCurrentIndex(int(cfg.get("fix_level", 2)))
        self.level_combo.currentIndexChanged.connect(self._level_changed)
        ha.addWidget(self.mode_combo)
        ha.addWidget(self.level_combo)

        # the prompt's detected language (HU / EN / HU+EN): suggestions and the rewrite use it
        self.lang_label = QLabel(objectName="hint")
        self.lang_label.hide()

        bottom.addWidget(self.help_actions)
        bottom.addStretch()
        bottom.addWidget(self.lang_label)
        bottom.addWidget(self.tab_help)
        bottom.addWidget(self.tab_saved)
        bottom.addWidget(self.rerun_btn)
        bottom.addWidget(gear)
        lay.addWidget(self.bottom)
        self._cover = (0, 0)
        self._edit_base = 28                   # base height from the size of Claude's box
        # the text box and the preview grow with the content (upwards); they scroll only at a
        # given share of the screen, so no line is ever hidden
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.edit.document().documentLayout().documentSizeChanged.connect(
            lambda _s: self._grow())
        self.preview.document().documentLayout().documentSizeChanged.connect(
            lambda _s: self._grow())
        self.edit.ghost_changed.connect(self._grow)
        self.edit.ghost_changed.connect(self._refresh_guide)

        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self._start_analysis)
        self._saved_items: list[saved.Saved] = []
        self.retranslate()
        self._apply_card_layout()

    def retranslate(self) -> None:
        """The interface texts in the configured language (at startup and on language change)."""
        self.score_chip.retranslate()
        self.guide.retranslate()
        self.more_btn.setToolTip(t("g_more"))
        self.back_btn.setText(t("g_back"))
        for key, b in self.rate_btns.items():
            b.setText(t("rate_" + key))
        self.fb_skip.setText(t("not_now"))
        self._set_hint()
        self.use_btn.setText(t("use_it"))
        self.keep_btn.setText(t("keep_orig"))
        self.answers_btn.setText(t("gm_add_answers"))
        self.search.setPlaceholderText(t("search_ph"))
        self.rewrite_btn.setText(t("rewrite"))
        self.rewrite_btn.setToolTip(t("rewrite_tip"))
        self.save_btn.setText(t("save"))
        self.save_btn.setToolTip(t("save_tip", **vault.ui_names(self.cfg["vault_path"])))
        self.tab_help.setText(t("tab_help"))
        self.tab_saved.setText(t("tab_saved"))
        self.tab_saved.setToolTip(t("tab_saved_tip"))
        self.gear.setToolTip(t("settings"))
        self.rerun_btn.setToolTip(t("rerun_tip"))
        self.mode_combo.setToolTip(t("mode_tip"))
        for i in range(self.level_combo.count()):
            lvl = self.level_combo.itemData(i)
            self.level_combo.setItemText(
                i, t("level_item", name=t(f"level_{lvl}")) if lvl else t("level_item_off"))
        self.level_combo.setToolTip(t("level_tip"))
        self.tip.retranslate()
        if self.cover_tip:
            self.cover_tip.retranslate()
        self._fill_modes()
        if self._pending:
            self.set_pending(self._pending)
        self._lang = None                      # the language indicator's tooltip is rewritten too
        self._update_lang(self.edit.toPlainText())
        self._render_scores(self._scores, self._after)
        if self._qs or self._filled:
            self._show_questions()
        self._render_fixes()
        if self.page_saved.isVisible():
            self._show_tab(1)

    # -- size -----------------------------------------------------------
    def _relayout(self) -> None:
        QTimer.singleShot(0, self._do_relayout)
        if self._discreet:                  # a card's new rows have their final height only a round later
            QTimer.singleShot(30, self._do_relayout)

    def _do_relayout(self) -> None:
        self._sync_view()
        self._fit()
        self.resized.emit()
        self._place_tip()          # the highlight may move with the size change
        self._place_perch()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_perch()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.visible_changed.emit(True)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.visible_changed.emit(False)

    def card_anchor(self) -> tuple[float, float, float]:
        """The edge the ghost sits on while the panel is open (global, logical px): the card's top,
        with the ghost 16 px in from its left (where the Talking ghost's perch was)."""
        tl = self.card.mapToGlobal(QPoint(0, 0))
        return (tl.x() + 16 - ghost.INSET, tl.x() + self.card.width() - 16 + ghost.INSET, tl.y())

    def _place_perch(self) -> None:
        card = self.card.geometry()
        self.perch.move(card.left() + 16, card.top() - PERCH_SIZE + 3)
        self.perch.raise_()

    def _fit(self) -> None:
        """Height for the ACTUAL width (adjustSize would compute the wrapped questions and
        wrapping options with the sizeHint width and cut them off)."""
        lay = self.layout()
        # When hiding (e.g. collapsing the questions) the nested layouts keep the old, bigger
        # heightForWidth value cached: all of them are invalidated before measuring.
        for child in self.findChildren(QLayout):
            child.invalidate()
        lay.invalidate()
        # pending LayoutRequest events are processed first, otherwise we would measure the old size
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        lay.activate()
        w = self.width()
        h = lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        self.resize(w, max(h, lay.totalMinimumSize().height()))

    def place_card(self, width: int) -> None:
        """"Ghost only": the card is as wide as asked and as high as its content."""
        if self._cover != (width, 0):
            self._cover = (width, 0)
            self.card.setMinimumHeight(0)
            self.setFixedWidth(width + 2 * PANEL_PAD)
            self._fit()

    def cover(self, width: int, height: int) -> None:
        """In the default state the card is exactly the size of Claude's box: the text box gets
        whatever room is left after the margins and the button row."""
        if self._cover == (width, height):
            return
        self._cover = (width, height)
        self.setFixedWidth(width + 2 * PANEL_PAD)
        self._edit_base = max(28, height - self._chrome_height())
        self.card.setMinimumHeight(height)
        self._grow(relayout=False)
        self._fit()

    def _chrome_height(self) -> int:
        """How much of the card everything except the text box takes."""
        m = self.card_lay.contentsMargins()
        spacing = self.card_lay.spacing()
        g = theme.current()["guided"]
        if not g:
            return m.top() + m.bottom() + self.bottom.sizeHint().height() + spacing
        pad = self.inset_lay.contentsMargins()
        guide_h = g["guide_min"] + self.inset_lay.spacing() if g["guide_min"] else 0
        return (m.top() + m.bottom() + self.head.sizeHint().height() + spacing
                + pad.top() + pad.bottom() + guide_h)

    def _apply_card_layout(self) -> None:
        """The theme decides the layout: button row, or guided card (header + one step)."""
        g = theme.current()["guided"]
        self._guided = bool(g)
        kind = theme.discreet()
        if kind != "cover":
            self._aside = True
        self._dock_edit(kind == "cover")
        self._set_discreet("ghost" if kind == "cover" and self._aside else kind)
        self.head.setVisible(self._guided)
        self.bottom.setVisible(not self._guided and not self._discreet)
        self.tip.hide()
        if g:
            self.head_lay.insertWidget(1, self.mode_combo)
            self.head_lay.insertWidget(3, self.lang_label)
            self.lang_label.setObjectName("headHint")
        else:
            self.actions_lay.insertWidget(self.actions_lay.indexOf(self.level_combo), self.mode_combo)
            self.bottom_lay.insertWidget(2, self.lang_label)
            self.lang_label.setObjectName("hint")
        self.lang_label.style().unpolish(self.lang_label)
        self.lang_label.style().polish(self.lang_label)
        self.card_lay.setContentsMargins(*(g["margins"] if g else (14, 10, 12, 8)))
        self.inset_lay.setContentsMargins(*(g["inset_pad"] if g else (0, 0, 0, 0)))
        # position of the header: above the text, below it for the Talking ghost
        self.card_lay.removeWidget(self.head)
        self.card_lay.insertWidget(1 if g and g["head_below"] else 0, self.head)
        # the ghost window sits on the card now (Bubble): no ghost inside the card
        self.head_mark.setVisible(False)
        speech = bool(g) and g["speech"]
        self.perch.setVisible(False)
        (self.speech.lay if speech else self.inset_lay).addWidget(self.guide)
        self.guide.setMinimumHeight(g["guide_min"] if g else 0)
        self.outer.setContentsMargins(PANEL_PAD, PERCH_TOP if speech else PANEL_PAD,
                                      PANEL_PAD, PANEL_PAD)
        self.speech_row.setVisible(False)
        self.back_btn.setVisible(self._guided and self._tab == 1)
        self.score_chip.setToolTip(self.score_view.toolTip())
        self._score_open = False
        self._guide_key = None
        self.guide.setVisible(self._guided and self._tab == 0)
        self._show_questions()
        self._render_fixes()
        self._render_scores(self._scores, self._after)
        self._render_guide()
        # the card's frame and the text box's base height differ; the moved items give their final
        # sizes only in the next round, so we measure once more then
        self._remeasure_cover()
        QTimer.singleShot(0, self._remeasure_cover)

    def _remeasure_cover(self) -> None:
        if self._discreet:
            self._style_cover()
            self._cover = (0, 0)
            self.resized.emit()
        elif self._cover[0]:
            cover, self._cover = self._cover, (0, 0)
            self.cover(*cover)
            self.resized.emit()

    def _screen_h(self) -> int:
        scr = self.screen() or QApplication.primaryScreen()
        return scr.availableGeometry().height() if scr else 900

    def _grow(self, relayout: bool = True) -> None:
        """The text box grows with the typed lines (like Claude's box), the preview with the
        text's length. The upper limit is a share of the screen; above it, it scrolls."""
        scr_h = self._screen_h()
        # text box
        doc = self.edit.document()
        lines = max(1.0, doc.size().height())      # QPlainTextEdit: the number of (wrapped) lines
        lines += self.edit.ghost_extra_lines()      # the predictive continuation must fit too
        fm = self.edit.fontMetrics()
        want = int(lines * fm.lineSpacing() + 2 * doc.documentMargin()
                   + 2 * self.edit.frameWidth() + 6)
        base = self._edit_base
        if self._discreet == "cover":               # exactly its lines: it must fit the app's own line
            want, base = round(lines) * fm.lineSpacing() + 2, 0
            scr_h = min(scr_h, max(3 * fm.lineSpacing(), self._cover_room) / 0.45)      # and stay on the screen
        edit_h = max(base, min(want, int(scr_h * 0.45)))
        changed = False
        if self.edit.height() != edit_h or self.edit.minimumHeight() != edit_h:
            self.edit.setFixedHeight(edit_h)
            self.edit.ensureCursorVisible()      # at the upper limit the cursor and the ghost stay visible
            changed = True
        # preview (diff)
        if self.preview.isVisible():
            pd = self.preview.document()
            vw = self.preview.viewport().width()
            if vw > 0:
                pd.setTextWidth(vw)
            ph = int(pd.size().height() + 2 * self.preview.frameWidth() + 10)
            prev_h = max(60, min(ph, int(scr_h * 0.30)))
            if self.preview.minimumHeight() != prev_h:
                self.preview.setFixedHeight(prev_h)
                changed = True
        if changed and relayout:
            self._relayout()

    def _set_status(self, text: str) -> None:
        self.status.setText(text)
        if self.status.isVisible() != bool(text):
            self.status.setVisible(bool(text))
            self._relayout()

    # -- tabs -----------------------------------------------------------
    def _show_tab(self, idx: int) -> None:
        self.tab_help.setChecked(idx == 0)
        self.tab_saved.setChecked(idx == 1)
        self._tab = idx
        self.page_help.setVisible(idx == 0)
        self.help_actions.setVisible(idx == 0)
        self.page_saved.setVisible(idx == 1)
        self.back_btn.setVisible(self._guided and idx == 1)
        self._render_guide()
        if idx == 1:
            self._reload_saved()
            self._set_status(t("saved_hint", app=self._app()))
            self.search.setFocus()
        else:
            self._set_status("")
            self.edit.setFocus()
        self._relayout()

    # -- keys -----------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit and event.type() == QEvent.KeyPress:
            key, mods = event.key(), event.modifiers()
            if self._discreet == "cover" and (done := self._cover_key(event)) is not None:
                return done
            if key in (Qt.Key_Return, Qt.Key_Enter) and mods & Qt.ControlModifier:
                self._submit(send=True)
                return True
            if key == Qt.Key_Escape:
                self._submit(send=False)
                return True
            if key == Qt.Key_F5:
                self._manual_rerun()
                return True
            # next-prompt suggestions (only in the empty editor, so Tab is free here)
            if self.suggestions_shown():
                if key == Qt.Key_Tab and not mods:
                    self._accept_suggestion(0)
                    return True
                if mods & Qt.AltModifier and int(Qt.Key_1) <= int(key) <= int(Qt.Key_9):
                    self._accept_suggestion(int(key) - int(Qt.Key_1))
                    return True
            # skill suggestions: their own key (Tab belongs to predictive text, the blue suggestion and the guided
            # card), so it works in every theme and next to every other suggestion
            if key == Qt.Key_Space and self._rec and \
                    mods & ~Qt.KeypadModifier in (Qt.ControlModifier, Qt.ControlModifier | Qt.ShiftModifier):
                if mods & Qt.ShiftModifier:
                    self._reject_rec()
                else:
                    self._accept_rec()
                return True
            if self._guided and self._guided_key(key, mods):
                return True
            # the active (more strongly highlighted) suggestion: Tab = accept, Shift+Tab = reject.
            # Without a suggestion Tab works as usual.
            # predictive text: if a ghost is visible, Tab accepts it (before the suggestion)
            # Tab = the next word; two quick Tabs (within DOUBLE_TAB_S) = the whole suggestion
            if key == Qt.Key_Tab and not mods and self.edit.ghost() and self._ghost_visible():
                now = time.monotonic()
                double = now - self._last_tab < DOUBLE_TAB_S
                self._last_tab = 0.0 if double else now
                self._accept_ghost(whole=double)
                return True
            if key == Qt.Key_Right and mods & Qt.ControlModifier and self._ghost_visible():
                self._accept_ghost(whole=False)          # Ctrl+→: only the next word
                return True
            if key == Qt.Key_Tab and not mods and self._edits:
                self._accept_active()
                return True
            if key == Qt.Key_Backtab and self._edits:   # a Shift+Tab Qt-ban Key_Backtab
                self._reject_active()
                return True
        return super().eventFilter(obj, event)

    def _submit(self, send: bool, text: str | None = None, from_saved: bool = False) -> None:
        if text is None:
            self._flush_answers()     # an answer not yet turned into a sentence must not be lost either
        text = (text if text is not None else self.edit.toPlainText()).strip()
        if not text:
            self.empty_submit.emit()
            self.hide()
            return
        self.timer.stop()
        self.deep_timer.stop()        # no expensive round is paid for sent text
        self._set_status(t("sending") if send else t("handing"))
        self.edit.setEnabled(False)
        self._delivering = (text, send, from_saved)
        self._deliver(text, send)

    def on_delivered(self, ok: bool, message: str) -> None:
        self.edit.setEnabled(True)
        if ok:
            self._reset_notes()                # the next prompt chooses its own notes
            if self._delivering and self._delivering[1]:
                self.sent.emit(self._delivering[0])
            self._log_delivery()
            if not self._delivering or not self._delivering[2]:
                self._suppress = True
                self.edit.clear()
                self._suppress = False
                self._reset_suggestions()
                self._render_suggestions()
            self._delivering = None
            self._show_tab(0)
            self.hide()
        else:
            self._delivering = None
            self._set_status(t("deliver_failed", msg=message))
            if self._discreet == "cover":
                self.notice.emit(t("deliver_failed", msg=message))
            self.edit.setFocus()

    # -- log ------------------------------------------------------------
    def _log(self, fn, *args) -> None:
        """A logging error (e.g. a locked file) must never block using the app."""
        try:
            fn(*args)
        except (OSError, KeyError, TypeError) as exc:
            print(f"napló hiba: {exc}", flush=True)

    def _log_delivery(self) -> None:
        if not self._delivering:
            return
        text, send, from_saved = self._delivering
        if from_saved:
            s, scores = journal.new_session(self.cfg["mode"], source="mentett"), None
        else:
            s = self._session or journal.new_session(self.cfg["mode"])
            scores = self._scores
            self._log(journal.add_answers, s, self._answers)
            for e in self._edits:      # suggestions left pending: the user did not decide
                self._log(journal.add_edit, s, self._edits_level, e, "nem döntött")
            self._session = None
        s.update(self._session_meta(text))
        self._log(journal.finish, s, "send" if send else "paste", text, scores)
        sugg = s.get("suggestion")
        if not sugg or sugg.get("edited"):  # an unedited suggestion is not the user's writing
            self.vocab.add_text(text)          # the vocabulary learns from your own prompts
        self.learner.refresh()             # new acceptances/rejections count immediately
        if not from_saved:
            self._vault_log(s)
        if send:
            self.set_pending(s)

    def _vault_log(self, s: dict) -> None:
        """The finished session into the vault's daily prompt log note (if enabled)."""
        if not self.cfg.get("vault_log", True):
            return
        try:
            promptlog.append_session(self.cfg["vault_path"], s, self._project, self._mode().title)
        except OSError as exc:
            print(f"vault-napló hiba: {exc}", flush=True)

    def flush_on_exit(self) -> None:
        """On quit (Quit menu, Ctrl+C, Windows sign-out/shutdown) the unsent prompt left in the
        panel also goes to the log and the vault (marked "quit").
        Runs once, even if several quit signals arrive."""
        if self._exit_flushed:
            return
        self._exit_flushed = True
        self._settle_gone(sent=False)
        if self._discreet == "ghost":          # the mirrored text is still in the app's own field;
            #                                    only the editor's own draft would be lost
            self._drop_mirror()
            self._suppress = True
            self.edit.setPlainText(self._stash)
            self._suppress = False
        text = self.edit.toPlainText().strip()
        if not text:
            return
        s = self._ensure_session()
        self._log(journal.add_answers, s, self._answers)
        for e in self._edits:          # suggestions left pending: the user did not decide
            self._log(journal.add_edit, s, self._edits_level, e, "nem döntött")
        s.update(self._session_meta(text))
        self._log(journal.finish, s, "quit", text, self._scores)
        self._vault_log(s)
        self._session = None

    def _vault_log_rewrite(self, s: dict, original: str, rewrite: dict) -> None:
        """Into the vault right at rewrite time: the original and the improved version are kept even
        if you never send the prompt (the session entry completes it later)."""
        if not self.cfg.get("vault_log", True):
            return
        try:
            if promptlog.append_rewrite(self.cfg["vault_path"], s["id"], original, rewrite,
                                        self._scores, self._session_meta(original),
                                        self._mode().title):
                rewrite["vault_logged"] = True
        except OSError as exc:
            print(f"vault-napló hiba: {exc}", flush=True)

    def _ensure_session(self) -> dict:
        if self._session is None:
            self._session = journal.new_session(self.cfg["mode"])
        return self._session

    def set_pending(self, s: dict | None) -> None:
        """Feedback request for the previous sent prompt (at the top of the panel)."""
        self._pending = s
        if s:
            first = " ".join(s.get("final_text", "").split())
            first = first[:70] + ("…" if len(first) > 70 else "")
            self.fb_label.setText(t("fb_question", app=self._app(), first=first))
        self.fb_bar.setVisible(bool(s))
        self.feedback_pending.emit(bool(s))
        self._relayout()

    def _rate(self, rating: str | None) -> None:
        if rating and self._pending:
            self._log(journal.feedback, self._pending["id"], rating)
            if self.cfg.get("vault_log", True) and \
                    not promptlog.is_private(self._pending.get("final_text", "")):
                self._log(promptlog.append_feedback, self.cfg["vault_path"],
                          self._pending["id"], rating)
            self._set_status(t("fb_thanks"))
        self.set_pending(None)

    def open(self) -> None:
        if not self.isVisible():
            self._refresh_modes()          # the modes can be edited in Obsidian
            fade_in(self, 180)
            # cover() measures before showing, when Qt has not laid out the never-seen child items yet
            # (stale size cache, e.g. 359 px instead of the correct 229);
            # afterwards only a content change would re-measure. So after show() (still at 0 opacity,
            # without a flash) we measure again; the resized signal also puts the bottom edge in place.
            self._do_relayout()
        self.raise_()
        self.activateWindow()
        (self.search if self.page_saved.isVisible() else self.edit).setFocus()

    # -- scoring --------------------------------------------------------
    def _render_scores(self, before: dict | None, after: dict | None = None) -> None:
        """Big score and per-dimension bars; with `after`, also the before → after change."""
        shown = after or before
        if not shown:
            self.score_value.emit(-1)
            self.score_view.clear()
            self._relayout()
            return
        self.score_value.emit(int(shown.get("score", -1)))
        rows = []
        for dim in analyzer.DIMS:
            if dim not in shown["scores"]:
                continue
            if after:
                rows.append((t("dim_" + dim), before["scores"].get(dim) if before else None,
                             after["scores"][dim]))
            else:
                rows.append((t("dim_" + dim), shown["scores"][dim], None))
        if after:
            self.score_view.show_scores(rows, before["score"] if before else None, after["score"])
        else:
            self.score_view.show_scores(rows, shown["score"], None)
        self.score_view.setVisible(not self._guided or self._score_open or bool(after))
        self._relayout()

    def _score_level(self, level: float) -> None:
        """The card's sunrise, glow and edge grow stronger with the score."""
        self.card.set_level(level)
        th = theme.current()
        alpha = int(th["glow_min"] + (th["glow_max"] - th["glow_min"]) * level)
        if abs(alpha - self._glow_alpha) >= 6:     # recomputing the shadow is expensive; throttled
            self._glow_alpha = alpha
            self._card_glow.setColor(QColor(*th["glow"], alpha))
        self.level_changed.emit(level)

    def apply_theme(self, theme_id: object) -> None:
        """Switch the theme at runtime: also called from Settings as a live preview."""
        theme.set_current(theme_id)
        th = theme.current()
        self.setStyleSheet(theme.style_sheet(th))
        self._glow_alpha = th["glow_min"]
        self._card_glow.setColor(QColor(*th["glow"], self._glow_alpha))
        self.card.update()
        self.score_view.update()
        self.edit.viewport().update()
        self._apply_card_layout()
        self.theme_changed.emit()
        self._relayout()

    def apply_dark(self, on: object) -> None:
        """Switch dark mode at runtime; also called from Settings as a live preview."""
        theme.set_dark(on)
        self.apply_theme(theme.current_id())

    # -- analysis -------------------------------------------------------
    def _on_text(self) -> None:
        if self._suppress:
            return
        sugg = self._session.get("suggestion") if self._session else None
        if sugg and not sugg.get("edited"):
            sugg["edited"] = True              # typed by hand: from now on it is the user's writing
        self._render_suggestions()
        self._hide_preview()
        self._after = None
        self._seq += 1          # the result of the running analysis/rewrite is stale
        self.rewrite_btn.setEnabled(True)
        text = self.edit.toPlainText().strip()
        if not text:
            self._reset_notes()
        if text:
            self._ensure_session()
        elif self._session is not None:
            # the text was deleted: an abandoned session (only if there was an analysis)
            if self._session["analyses"]:
                self._log(journal.add_answers, self._session, self._answers)
                self._session.update(self._session_meta(self._session["analyses"][0]["text"]))
                self._log(journal.finish, self._session, "abandon", "", None)
                self._vault_log(self._session)
            self._session = None
        self._update_lang(text)
        # only the valid suggestions stay: typing into a highlighted part loses that
        # suggestion; typing elsewhere keeps the highlight in place (QTextCursor follows it)
        self._edits = [e for e in self._edits if self._edit_valid(e)]
        self._render_fixes()
        if len(text) >= self.cfg["min_chars"]:
            self._render_scores(self._scores)   # the old score stays until the re-analysis
            self.timer.start(self.cfg["pause_ms"])
            self._asked = False                 # "Ghost only": the next opening of the menu asks again
            if not self._discreet:
                self.deep_timer.start(DEEP_PAUSE_MS)
        else:
            self.timer.stop()
            self.deep_timer.stop()
            self._reset_suggestions()

    def _run(self, fn, slot, new_seq: bool = True) -> None:
        """Runs on a background thread; stale results are dropped by `seq`.
        new_seq=False: a parallel call belonging to the same round (e.g. score + questions)."""
        if new_seq:
            self._seq += 1
        w = Worker(self._seq, fn)
        self._workers.add(w)
        w.done.connect(lambda seq, res, err, w=w: self._finish(w, seq, res, err, slot))
        w.start()

    def _finish(self, w: Worker, seq: int, res, err: str, slot) -> None:
        self._workers.discard(w)
        if slot == self._scores_done:          # a scoring call ended, used or dropped as stale
            self._scoring = max(0, self._scoring - 1)
            if not self._scoring:
                self.thinking.emit(False)
        if seq == self._seq:
            slot(res, err)

    def _start_analysis(self) -> None:
        """After the short typing pause it only scores (Jev is almost free, ~1 s). Questions and
        automatic fixes are the expensive round (_maybe_deep), after a longer pause."""
        self._refresh_rec()             # locally, without API (in offline mode too)
        text, cfg = self.edit.toPlainText().strip(), dict(self.cfg)
        self._analyzed_text = text
        self._t0 = time.time()
        self._score_ms = None
        mode, path, language = self._mode_text(), cfg["vault_path"], self._lang
        self._seq += 1
        self._scoring += 1
        self.thinking.emit(True)
        self._run(lambda: analyzer.score(text, cfg, mode, vault.load_bank(path), language),
                  self._scores_done, new_seq=False)

    def _maybe_deep(self, force: bool = False) -> None:
        """Expensive round (questions + fixes): only on a substantive change (or on request), and
        only one at a time; if the text changed while it ran, one catch-up round follows at the end."""
        text = self.edit.toPlainText().strip()
        if len(text) < self.cfg["min_chars"]:
            return
        if self._discreet and not self._asked:  # every typed prompt passes here: only on request
            self._deep_pending = False
            return
        force = force or self._deep_requested or self.cfg["mode"] == "offline"
        self._deep_requested = False
        if self._deep_busy:
            self._deep_pending = True
            self._deep_force = self._deep_force or force
            return
        if force or substantive_change(self._deep_text, text):
            self._start_deep(text)

    def _deep_ms(self) -> int:
        """Time of the expensive round so far (for the log; scoring starts with its own timer)."""
        return int((time.time() - self._deep_t0) * 1000)

    def _manual_rerun(self) -> None:
        """↻ button / F5: immediate re-analysis, regardless of changes."""
        if len(self.edit.toPlainText().strip()) >= self.cfg["min_chars"]:
            self.timer.start(0)
            self._maybe_deep(force=True)

    def _run_deep(self, fn, slot) -> None:
        """Like _run, but with the expensive round's own sequence number: a few letters typed
        meanwhile do not throw away the already paid result (_fix_done finds the suggestions in the current text)."""
        self._deep_busy += 1
        w = Worker(self._deep_seq, fn)
        self._workers.add(w)
        w.done.connect(lambda seq, res, err, w=w: self._deep_finish(w, seq, res, err, slot))
        w.start()

    def _deep_finish(self, w: Worker, seq: int, res, err: str, slot) -> None:
        self._workers.discard(w)
        self._deep_busy -= 1
        if seq == self._deep_seq:
            slot(res, err)
        if not self._deep_busy:
            self._busy = False
            self.score_chip.set_busy(False)
            self._refresh_guide()
            if self._discreet:
                self._relayout()                # "Analyzing…" goes, or "no suggestions" comes
        if not self._deep_busy and self._deep_pending:
            force, self._deep_pending, self._deep_force = self._deep_force, False, False
            self._maybe_deep(force)

    def _start_deep(self, text: str) -> None:
        """Two parallel calls: questions (~3-4 s) and, if enabled, automatic fixes. Each
        shows its own result as soon as it arrives."""
        cfg = dict(self.cfg)
        self._deep_seq += 1
        self._deep_t0 = time.time()
        self._deep_text = self._deep_analyzed = text
        # snapshot of the answered questions: the answer's `covered` indexes refer to it
        answered = [{"id": q["id"], "question": q["question"], "answer": _answer_of(q) or MINDEGY}
                    for q in self._qs if _is_answered(q)]
        self._sent_answered = [a["question"] for a in answered]
        if self._guided:               # the card does not jump: the number fades, the bar shows it
            self._busy = True
            self.score_chip.set_busy(True)
            self._refresh_guide()
        else:
            self._set_status(t("analyzing"))
        project, mode, path = self._project, self._mode_text(), cfg["vault_path"]
        prefs = self.learner.preference_text()     # the habits learned from the log, for the model
        language = self._lang                      # within one round both calls get the same
        notes = self._vault_block(text)            # local search, milliseconds, no model call
        self._run_deep(lambda: analyzer.questions(text, vault.load_bank(path), cfg, answered,
                                                  _with_notes(_with_prefs(vault.load_context(path, project),
                                                                          prefs), notes),
                                                  mode, language),
                       self._questions_done)
        level = self.level_combo.currentData() or 0
        if level and cfg["mode"] == "api":
            self._run_deep(lambda: analyzer.autofix(text, level, cfg,
                                                    _with_notes(_with_prefs(vault.load_context(path, project),
                                                                            prefs), notes),
                                                    mode, language),
                           lambda res, err: self._fix_done(res, err, level))

    def _update_lang(self, text: str) -> None:
        """Detecting the prompt's language while typing (cheap heuristic) + the indicator."""
        prev, self._lang = self._lang, lang.detect(text)
        short = lang.SHORT.get(self._lang, "")
        if prev is None or short != self.lang_label.text() or \
                self.lang_label.isHidden() == bool(short):
            self.lang_label.setText(short)
            self.lang_label.setToolTip(
                t("lang_tip", name=t("lang_" + self._lang)) if short else "")
            self.lang_label.setVisible(bool(short))

    def _session_meta(self, text: str) -> dict:
        """The context that goes to the log: mode, project, surface and the prompt's language."""
        return {"prompt_mode": self.cfg.get("prompt_mode", ""), "project": self._project,
                "target": self._target, "lang": lang.detect(text)}

    def _app(self) -> str:
        """Whom the prompt goes to on the current surface (Claude, ChatGPT)."""
        return assistant_of(self._target)

    def set_target(self, target: str) -> None:
        """Which surface we are over (Claude desktop, claude.ai, Claude Code, ChatGPT). Surface profile:
        the mode last chosen on the surface (Coding by default in Claude Code); the project
        card's `pb_mod:` field overrides it."""
        if not target or target == self._target:
            return
        old, self._target = self._target, target
        self.clear_suggestions()               # they belong to the other surface's chat
        self.setToolTip(f"Prompt Buddy · {target}")
        self._set_hint()
        if hasattr(self, "rec_line"):      # the old surface's suggestion may not be launchable here
            self._refresh_rec()
        # the surface being left remembers its mode (otherwise Claude Code's Coding mode would
        # "stick" to the desktop app); a mode from the project card does not belong to the surface
        if old and self._mode_src != "project":
            self._remember_target_mode(old)
        if modes.project_mode(self.cfg["vault_path"], self._project):
            return
        want = (self.cfg.get("target_modes") or {}).get(target) or \
            modes.TARGET_DEFAULT_MODE.get(target)
        if want and want != self.cfg.get("prompt_mode") and self.mode_combo.findData(want) >= 0:
            self._select_mode(want, auto=True)
            self._mode_src = "target"
            self._set_status(t("mode_by_target", target=target, mode=self._mode_title()))

    def _remember_target_mode(self, target: str) -> None:
        self.cfg["target_modes"] = {**(self.cfg.get("target_modes") or {}),
                                    target: self.cfg.get("prompt_mode", modes.GENERAL)}
        config.save(self.cfg)

    def _mode_text(self) -> str:
        """The mode text for the model, with the surface note (e.g. Claude Code: agent)."""
        return modes.with_target(self._mode().text, self._target)

    def _mode_title(self, m: modes.Mode | None = None) -> str:
        m = m or self._mode()
        return i18n.mode_title(m.id, m.title)

    def _elapsed_ms(self) -> int:
        return int((time.time() - self._t0) * 1000)

    def _scores_done(self, res, err: str) -> None:
        self.score_chip.set_busy(False)
        if err:
            self._set_status(f"⚠ {err}")
            return
        self._score_ms = self._elapsed_ms()
        self._scores = res
        self._render_scores(res)
        self.score_view.setToolTip(_provider_tip(res))
        self.score_chip.setToolTip(_provider_tip(res))
        self._refresh_guide()
        if self._session:
            self._log(journal.set_score, self._session, self._analyzed_text, res, self._score_ms)

    def _questions_done(self, res, err: str) -> None:
        self._busy = False
        self._refresh_guide()
        if err:
            self._set_status(f"⚠ {err}")
            return
        s = self._ensure_session()
        self._log(journal.add_answers, s, self._answers)   # the answers given so far
        scores = self._scores if self._score_ms is not None else {}
        self._log(journal.add_analysis, s, self._deep_analyzed, {**(scores or {}), **res},
                  self.cfg.get("prompt_mode", ""),
                  {"score": self._score_ms, "questions": self._deep_ms()})

        # An answered question stays, EXCEPT if the prompt itself already contains the answer
        # (the user wrote it in). New ones take the place of the unanswered ones.
        covered = {self._sent_answered[i] for i in res.get("covered", [])
                   if i < len(self._sent_answered)}
        keep = [q for q in self._qs if _is_answered(q) and q["question"] not in covered]
        gone = sum(1 for q in self._qs if _is_answered(q) and q["question"] in covered)
        kept = {q["question"] for q in keep}
        new = [{**q, "sel": [], "own": "", "mindegy": False}
               for q in res["questions"] if q["question"] not in kept
               and self.learner.allow_question(q.get("id", ""))]   # learned: you mostly skip it
        self._qs = keep + new[:3]
        off = {f["question"] for f in self._filled if not f["on"]}
        self._filled = [{**f, "on": f["question"] not in off} for f in res.get("filled", [])]
        self._show_questions()

        self._new_q = len(new[:3])
        self._update_q_toggle()
        self._set_status(t("covered_gone", n=gone) if gone else "")

    # -- the user's vault notes (context) ------------------------------------
    def _vault_block(self, text: str) -> str:
        """The excerpt block of the user's own notes for this prompt ('' when off). The chosen
        notes stay for the prompt, and the same notes give the same block (prompt caching)."""
        if not vault_reader.enabled(self.cfg):
            self._show_notes([])
            return ""
        try:
            index = vault_reader.index_for(self.cfg["vault_path"], vault_reader.folders_of(self.cfg))
            notes = self._picker.pick(index, text, self._project)
            if vault_reader.finder(self.cfg) == "ai":
                self._ask_pick(index, text)
            key = tuple((str(n.path), n.mtime) for n in notes)
            if key != self._vb_key:
                self._vb_key, self._vb = key, vault_reader.context_block(notes, text)
        except OSError:
            notes, self._vb_key, self._vb = [], (), ""
        self._show_notes(notes if self._vb else [])
        return self._vb

    def _ask_pick(self, index, text: str) -> None:
        """Phase C: the local result is unsure, so a cheap model picks from the candidates, in the
        background and once per prompt session. This round already went out with the local
        result; the next one uses the AI's choice. A failed pick is quiet (the local result stays)."""
        cands = self._picker.ai_candidates(index, text, self._project)
        if not cands:
            return
        cfg = dict(self.cfg)
        w = Worker(self._notes_gen, lambda: vault_reader.ai_pick(cfg, text, cands))
        self._pick_workers.add(w)
        w.done.connect(lambda seq, res, err, w=w: self._picked(w, seq, res, err))
        w.start()

    def _picked(self, w: Worker, seq: int, notes, err: str) -> None:
        self._pick_workers.discard(w)
        if seq == self._notes_gen and not err and notes is not None:
            self._picker.set_ai(notes)

    def _reset_notes(self) -> None:
        self._notes_gen += 1                   # a pick still running belongs to the old prompt
        self._picker.reset()
        self._vb_key, self._vb = (), ""
        self._show_notes([])

    def _show_notes(self, notes) -> None:
        if notes:
            self.notes_mark.setText("📎 " + t("notes_n", n=len(notes)))
            self.notes_mark.setToolTip("\n".join(n.title for n in notes))
        if self.notes_mark.isVisibleTo(self) != bool(notes):
            self.notes_mark.setVisible(bool(notes))
            self._relayout()               # its own row: the panel's height follows it

    # -- next-prompt suggestions ---------------------------------------------
    def set_suggestions(self, items: list[dict]) -> None:
        """2–3 suggestions for the next prompt ({"text", "score"}); shown only in the empty editor."""
        self._suggestions = list(items)[:nextprompt.MAX_ITEMS]
        self._render_suggestions()

    def clear_suggestions(self) -> None:
        self._suggestions = []
        self._render_suggestions()

    def suggestions_shown(self) -> bool:
        """Never over a draft. In every theme: in the guided card the empty editor has no step, so
        Tab and Alt+1…9 are free there (its questions need text)."""
        return bool(self._suggestions) and not self.edit.toPlainText().strip()

    def _render_suggestions(self) -> None:
        show = self.suggestions_shown()
        if show:
            for i, row in enumerate(self.sugg_rows):
                if i < len(self._suggestions):
                    it = self._suggestions[i]
                    row.setText(f"<b>{i + 1}</b> · {html.escape(it['text'])}")
                    row.show()
                else:
                    row.hide()
            self.sugg_hint.setText(t("sugg_hint"))
        if show != self.sugg_box.isVisibleTo(self):
            self.sugg_box.setVisible(show)
            self._relayout()

    def _accept_suggestion(self, i: int) -> None:
        """Inserts the chosen suggestion with its score. Nothing starts on its own afterwards (no
        predictive text, scoring, questions or fixes) until the user types by hand."""
        if not self.suggestions_shown() or not 0 <= i < len(self._suggestions):
            return
        item = self._suggestions[i]
        if self._discreet == "ghost":
            self._change_field("all", item["text"], lambda: self._field_taken(item["text"], suggestion=True))
            return
        self._suggestions = []
        for timer in (self.timer, self.deep_timer, self.ctimer):
            timer.stop()
        self._seq += 1                         # running analyses and completions are stale
        self._cseq += 1
        self._reset_suggestions()
        self._suppress = True
        self.edit.setPlainText(item["text"])
        self.edit.moveCursor(QTextCursor.MoveOperation.End)
        self._suppress = False
        self._set_ghost("", item["text"])
        self._session = journal.new_session(self.cfg["mode"])
        self._session["suggestion"] = {"text": item["text"], "edited": False}
        self._scores = None                    # no score yet: it comes when the user types by hand
        self._render_scores(None)
        self._update_lang(item["text"])
        self._render_suggestions()
        self.cheer.emit()
        self.edit.setFocus()

    def _reset_suggestions(self, keep_scores: bool = False) -> None:
        self._qs, self._filled = [], []
        self._new_q = 0
        self._edits = []
        self._busy = False
        self._draft = []
        self._answer_jobs = []
        self._deep_seq += 1
        self._deep_text, self._deep_pending = "", False
        self._deep_force = self._deep_requested = False
        self._rec, self._rec_skip, self._rec_done = None, set(), False   # new prompt: suggestions may come again
        self._render_rec()
        self.score_chip.set_busy(False)
        self._render_fixes()
        if not keep_scores:
            self._scores = self._after = None
            self.score_view.clear()
            self.score_value.emit(-1)          # no score: the ghost takes its own colour again
        self._show_questions()
        self._set_status("")

    # -- collapsible questions row ----------------------------------------
    def _toggle_questions(self, on: bool) -> None:
        self.cfg["questions_open"] = on
        config.save(self.cfg)
        if on:
            self._new_q = 0
        self._show_questions()

    def _update_q_toggle(self) -> None:
        if self._guided:
            return
        has = bool(self._qs or self._filled)
        self.q_toggle.setVisible(has)
        if not has:
            return
        answered = sum(1 for q in self._qs if _is_answered(q))
        text = f"{'▾' if self.q_toggle.isChecked() else '▸'} " + t("q_toggle", n=len(self._qs))
        text += t("q_answered", n=answered) if answered else ")"
        if self._filled:
            text += "  ·  " + t("q_filled", n=len(self._filled))
        if self._new_q and not self.q_toggle.isChecked():
            text += "  ·  " + t("q_new", n=self._new_q)
        self.q_toggle.setText(text)

    # -- automatic fixes: blue highlight + bubble ---------------------------
    def _fix_done(self, edits, err: str, level: int) -> None:
        if err:
            self._set_status(t("fix_error", err=err))
            return
        rejected = self._session.get("rejected_fix", []) if self._session else []
        text, doc = self.edit.toPlainText(), self.edit.document()
        spans, appends = [], []
        hidden = 0
        for e in edits:
            if [e["find"], e["replace"]] in rejected:
                continue
            if not self.learner.allow_edit(e["category"]):   # learned: you mostly reject this
                hidden += 1
                continue
            if e["op"] == "append":
                if e["replace"] not in text:
                    appends.append(dict(e))
                continue
            # the text may have changed since the analysis: look it up in the current text,
            # and mark it with a cursor bound to the document; Qt follows it during further typing
            idx = text.find(e["find"])
            if idx < 0:
                continue
            cur = QTextCursor(doc)
            cur.setPosition(idx)
            cur.setPosition(idx + len(e["find"]), QTextCursor.KeepAnchor)
            spans.append({**e, "cur": cur})
        spans.sort(key=lambda e: e["cur"].selectionStart())
        self._edits = spans + appends          # order in the text, appends at the end
        self._edits_level, self._active = level, 0
        if self._session is not None:
            self._session.setdefault("fix_runs", []).append(
                {"level": level, "n": len(edits), "hidden_by_learning": hidden,
                 "latency_ms": self._deep_ms()})
        self._render_fixes()

    def _edit_valid(self, e: dict) -> bool:
        """Still applicable: the highlighted part's text is unchanged (not typed into),
        or the sentence to append is not in the text yet."""
        text = self.edit.toPlainText()
        if e["op"] == "append":
            return e["replace"] not in text
        # The cursor grows with text typed right after it: look from the start,
        # and if the highlighted part is intact, narrow it back to the original length.
        cur, n = e["cur"], len(e["find"])
        start = cur.selectionStart()
        if text[start:start + n] != e["find"]:
            return False
        if cur.selectionEnd() != start + n:
            cur.setPosition(start)
            cur.setPosition(start + n, QTextCursor.KeepAnchor)
        return True

    def _render_fixes(self) -> None:
        """Highlight in the text (active: stronger blue, the others faint) + a bubble under the active one."""
        self._active = min(getattr(self, "_active", 0), max(len(self._edits) - 1, 0))
        sels = []
        for i, e in enumerate(self._edits):
            if e["op"] != "replace":
                continue
            fmt = QTextCharFormat()
            th = theme.current()
            fmt.setBackground(QColor(*th["mark"], th["mark_on"] if i == self._active else th["mark_off"]))
            sel = QTextEdit.ExtraSelection()
            sel.cursor, sel.format = QTextCursor(e["cur"]), fmt
            sels.append(sel)
        self.edit.setExtraSelections(sels)
        if self._discreet:
            self._fill_fix_list()
            self._relayout()
        self._place_tip()
        self._refresh_guide()
        if hasattr(self, "rec_line"):        # the blue suggestion takes priority for Tab
            self._update_rec_active()

    def _place_cover_tip(self) -> None:
        """"Chameleon": the bubble is a window of its own, above the highlight (the app's buttons are below)."""
        tip = self.cover_tip
        if self._discreet != "cover" or not self._edits or not self.cover_win.isVisible() or \
                not self.cfg.get("suggest_bubble", True):
            if tip:
                tip.hide()
            return
        if tip is None:
            tip = self.cover_tip = SuggestionBubble(None, self._accept_active, self._reject_active)
            tip.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                               | Qt.WindowDoesNotAcceptFocus)
            tip.setAttribute(Qt.WA_TranslucentBackground)
            tip.setAttribute(Qt.WA_ShowWithoutActivating)
            self._style_cover()
        e = self._edits[self._active]
        tip.show_edit(e, self._active + 1, len(self._edits), _category(e["category"]))
        anchor = QTextCursor(self.edit.document())
        if e["op"] == "replace":
            anchor.setPosition(e["cur"].selectionStart())
        else:
            anchor.movePosition(QTextCursor.End)
        at = self.edit.viewport().mapToGlobal(self.edit.cursorRect(anchor).topLeft())
        tip.setMaximumWidth(max(200, min(CARD_MAX_W, self.edit.width())))
        tip.adjustSize()
        left = self.edit.mapToGlobal(QPoint(0, 0)).x()
        tip.move(max(left, min(at.x() - 8, left + self.edit.width() - tip.width())), at.y() - tip.height() - 4)
        tip.show()
        tip.raise_()

    def _place_tip(self) -> None:
        """The bubble under the active highlight (above it if it does not fit); for appends at the text's end."""
        self._place_cover_tip()
        if self._guided or self._discreet or not self._edits or not self.page_help.isVisible() or \
                not self.cfg.get("suggest_bubble", True):
            self.tip.hide()       # with the bubble off: highlight + tooltip (on hover) stay
            return
        e = self._edits[self._active]
        self.tip.show_edit(e, self._active + 1, len(self._edits), _category(e["category"]))
        anchor = QTextCursor(self.edit.document())
        if e["op"] == "replace":
            anchor.setPosition(e["cur"].selectionStart())
        else:
            anchor.movePosition(QTextCursor.End)
        rect = self.edit.cursorRect(anchor)
        below = self.edit.viewport().mapTo(self.card, rect.bottomLeft())
        above = self.edit.viewport().mapTo(self.card, rect.topLeft())
        self.tip.setMaximumWidth(self.card.width() - 24)
        self.tip.adjustSize()
        x = max(8, min(below.x() - 8, self.card.width() - self.tip.width() - 8))
        y = below.y() + 4
        # do not cover the button row: if it does not fit under the text box, it goes above the highlight
        edit_bottom = self.edit.mapTo(self.card, self.edit.rect().bottomLeft()).y()
        if y + self.tip.height() > edit_bottom + 2:
            y = above.y() - self.tip.height() - 4
        self.tip.move(x, max(4, y))
        self.tip.show()
        self.tip.raise_()

    # -- guided card: one step at a time --------------------------------
    def _current_question(self) -> dict | None:
        return next((q for q in self._qs if not _is_answered(q)), None)

    def _current_step(self) -> str:
        return guide.next_step(bool(self.edit.toPlainText().strip()), self._ghost_visible(),
                               bool(self._edits), self._current_question() is not None,
                               self._busy or bool(self._answer_jobs),
                               self._scores["score"] if self._scores else None)

    def _refresh_guide(self) -> None:
        if self._guided:
            self.guide_timer.start(GUIDE_SETTLE_MS)

    def _render_guide(self) -> None:
        g = theme.current()["guided"]
        if not self._guided or not g:
            return
        self.guide.max_text_w = max(120, self.width() - 2 * PANEL_PAD - 190)
        step = guide.IDLE if self._tab == 1 else self._current_step()
        q = self._current_question() if step == guide.QUESTION else None
        note = t("hint", app=self._app()) if step == guide.IDLE and self.edit.toPlainText().strip() else ""
        fill = g["pill_bg"]
        if self._tab == 1 or not self.pv_row.isHidden():
            self.guide.clear()     # saved prompts and rewrite preview: something else to do there
            step, note = "", ""
        elif step == guide.GHOST:
            self.guide.show_pill(t("g_finish"), "2× Tab", True, t("g_word_note"))
        elif step == guide.FIX:
            e = self._edits[self._active]
            self.guide.show_pill(_change_text(e), "Tab", True, t(
                "g_fix_note", n=self._active + 1, total=len(self._edits),
                category=_category(e["category"])), tip=e["reason"])
        elif step == guide.QUESTION:
            self.guide.show_question(q, self._draft)
            fill = g["speech_light"]
        elif step in (guide.READY, guide.SEND):
            ready = step == guide.READY
            self.guide.show_pill(t("g_ready") if ready else t("g_send"), "Ctrl+Enter", False,
                                 ready=ready)
            fill = g["ready_bg"] if ready else fill
        elif step == guide.BUSY:
            self.guide.show_note(t("analyzing"))
            fill = g["speech_light"]
        elif note:
            self.guide.show_note(note)
            fill = g["speech_light"]
        else:
            self.guide.clear()
        shown = step not in ("", guide.IDLE) or bool(note)
        self.guide.setVisible(shown or not g["speech"])
        self.speech_row.setVisible(g["speech"] and shown)
        light = fill == g["speech_light"]
        self.speech.set_fill(fill, 10 if light else 3)
        self.guide.set_note_on_fill(g["speech"] and not light)
        # the question and the answer buttons get the full width, the short button only what it needs
        row = self.speech_row.layout()
        row.setStretch(0, 1 if q else 0)
        row.setStretch(1, 0 if q else 1)
        key = (step, note, q["question"] if q else "", self.guide.pill.text.text())
        if key != self._guide_key:
            self._guide_key = key
            self._relayout()

    def _guided_key(self, key: int, mods) -> bool:
        """Tab: accept the current step (for a ghost the next word, two quick Tabs the whole of it),
        Shift+Tab: reject it, Alt+1…9: answer the question."""
        if key == Qt.Key_Tab and not mods:
            if not self.edit.toPlainText().strip():
                return False
            now = time.monotonic()
            double = now - self._last_tab < DOUBLE_TAB_S
            self._last_tab = 0.0
            if self._current_step() == guide.GHOST:
                self._last_tab = 0.0 if double else now     # one Tab: the next word, two: the whole
                self._accept_ghost(whole=double)
                self.cheer.emit()
            elif not double:                   # the second of a double Tab must not accept the next step
                self._guide_accept(send=False)     # sending only with Ctrl+Enter or a click
            return True
        if key == Qt.Key_Backtab:
            self._guide_reject()
            return True
        if mods & Qt.AltModifier and Qt.Key_1 <= key <= Qt.Key_9 and \
                self._current_step() == guide.QUESTION:
            self._guide_pick(key - Qt.Key_1)
            return True
        return False

    def _guide_accept(self, send: bool = True) -> None:
        step = self._current_step()
        if step == guide.GHOST:
            self._accept_ghost(whole=True)
            self.cheer.emit()
        elif step == guide.FIX:
            self._accept_active()
        elif step in (guide.READY, guide.SEND) and send:
            self._submit(send=True)
            return
        self._render_guide()

    def _guide_reject(self) -> None:
        step = self._current_step()
        if step == guide.GHOST:
            self.ctimer.stop()
            self._cseq += 1                    # the running AI continuation must not bring it back either
            self._set_ghost("", self.edit.toPlainText())
        elif step == guide.FIX:
            self._reject_active()
        elif step == guide.QUESTION:
            q = self._current_question()
            q["mindegy"] = True                # this way the log learns it was not needed
            self._draft = []
        self._render_guide()
        self.edit.setFocus()

    def _guide_pick(self, index: int) -> None:
        q = self._current_question()
        if not q or index >= len(q["options"]):
            return
        option = q["options"][index]
        if q["multi"]:
            self._draft = [o for o in q["options"]
                           if (o in self._draft) != (o == option)]
            self._render_guide()
        else:
            q["sel"] = [option]
            self._commit_answer(q)
        self.edit.setFocus()

    def _guide_typed(self, text: str) -> None:
        q = self._current_question()
        if q:
            q["sel"], q["own"] = (self._draft if q["multi"] else []), text
            self._commit_answer(q)
        self.edit.setFocus()

    def _guide_finish(self) -> None:
        q = self._current_question()
        if q and self._draft:
            q["sel"] = self._draft
            self._commit_answer(q)
        self.edit.setFocus()

    def _commit_answer(self, q: dict) -> None:
        """The answer is there right away and the card moves on; the sentence is made in the
        background and goes to the end of the prompt. The new text starts a re-analysis, which changes the score."""
        self._draft = []
        job = {"question": q["question"], "answer": _answer_of(q)}
        self._answer_jobs.append(job)
        cfg, language = dict(self.cfg), self._lang
        w = Worker(0, lambda: analyzer.answer_sentence(job["question"], job["answer"], cfg, language))
        self._workers.add(w)
        w.done.connect(lambda _seq, res, err, w=w, job=job: self._answer_done(w, job, res, err))
        w.start()
        self._render_guide()

    def _answer_done(self, w: Worker, job: dict, res, err: str) -> None:
        self._workers.discard(w)
        if job not in self._answer_jobs:       # meanwhile the prompt was sent or deleted
            return
        self._answer_jobs.remove(job)
        self._append_sentence(res if not err and res else
                              analyzer.local_sentence(job["question"], job["answer"]))
        self.cheer.emit()

    def _flush_answers(self) -> None:
        jobs, self._answer_jobs = self._answer_jobs, []
        for job in jobs:
            self._append_sentence(analyzer.local_sentence(job["question"], job["answer"]))

    def _append_sentence(self, sentence: str) -> None:
        if self._discreet == "ghost":
            self._to_append.append(sentence)
            self._pump_answers()
            return
        text = self.edit.toPlainText()
        cur = QTextCursor(self.edit.document())
        cur.movePosition(QTextCursor.End)
        cur.insertText(("" if not text or text[-1].isspace() else " ") + sentence)
        self._deep_requested = True    # the new fact asks for a re-analysis, even for a short sentence
        self._render_guide()

    def _toggle_score(self) -> None:
        if not self._scores:
            QToolTip.showText(self.score_chip.mapToGlobal(self.score_chip.rect().bottomLeft()),
                              t("g_score_empty"), self.score_chip)
            return
        self._score_open = not self._score_open
        self.score_view.setVisible(self._score_open)
        self._relayout()

    @staticmethod
    def _combo_menu(menu: QMenu, title: str, combo: QComboBox) -> None:
        """A drop-down list as a submenu with a tick at the current entry."""
        sub = menu.addMenu(title)
        for i in range(combo.count()):
            act = sub.addAction(combo.itemText(i))
            act.setCheckable(True)
            act.setChecked(i == combo.currentIndex())
            act.triggered.connect(lambda _c=False, n=i: combo.setCurrentIndex(n))

    def _build_more_menu(self) -> QMenu:
        """Instead of the button row: everything that is needed less often than the next step."""
        menu = QMenu(self)
        rewrite = menu.addAction(t("rewrite"), self._start_rewrite)
        rewrite.setEnabled(self.rewrite_btn.isEnabled() and bool(self.edit.toPlainText().strip()))
        rewrite.setToolTip(t("rewrite_tip"))
        menu.addAction(t("save"), self._save_prompt)
        menu.addAction(t("g_back") if self._tab == 1 else t("g_saved"),
                       lambda: self._show_tab(0 if self._tab == 1 else 1))
        if self._project:
            menu.addAction(self.proj_btn.text(), self._open_project_card)
        self._combo_menu(menu, t("g_level"), self.level_combo)
        if self._filled:
            filled = menu.addMenu(t("g_filled"))
            for f in self._filled:
                act = filled.addAction(f"{f['question']} {f['answer']}")
                act.setCheckable(True)
                act.setChecked(f["on"])
                act.toggled.connect(lambda on, f=f: f.__setitem__("on", on))
        menu.addSeparator()
        menu.addAction(t("settings"), self._open_settings)
        return menu

    def _open_more(self) -> None:
        self._build_more_menu().exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomRight()))
        if self._tab == 0:
            self.edit.setFocus()

    # -- predictive text (ghost) --------------------------------------------
    def _ghost_visible(self) -> bool:
        cur = self.edit.textCursor()
        return bool(self.edit.ghost()) and cur.atEnd() and not cur.hasSelection()

    def _is_known(self, word: str) -> bool:
        """Whether it is a finished word per the vocabulary (e.g. "szkript"): then the followed ghost can be dropped."""
        return self.vocab.count(word) > 0

    def _set_ghost(self, ghost: str, base: str, source: str = "local") -> None:
        """source: "local" (personal n-gram) or "ai" – the log uses it to measure which layer
        saves more typing."""
        self._ghost_base = base
        if ghost:
            self._ghost_source = source
        self.edit.set_ghost(ghost)

    def _complete_on_text(self) -> None:
        """On every text change: if typing follows the ghost, the ghost shrinks; otherwise an
        immediate local word completion, and after a short pause an AI continuation."""
        mode = "off" if self._discreet == "ghost" else self.cfg.get("complete_mode", "ai")
        text = self.edit.toPlainText()
        self.ctimer.stop()
        self._cseq += 1                        # the result of the running AI request is stale
        if mode == "off" or self._suppress or not text.strip() or not self.edit.textCursor().atEnd():
            self._set_ghost("", text)
            return
        full = self._ghost_base + self.edit.ghost()
        following = (self.edit.ghost() and len(text) > len(self._ghost_base)
                     and text.startswith(self._ghost_base) and full.startswith(text))
        word = completer.current_word(text)
        rest = full[len(text):] if following else ""
        # the followed ghost can be dropped if the word is already finished and the ghost would extend
        # the same word (e.g. "szkript" + "ek"); a ghost continuing with the next word stays
        word_done = bool(word and rest[:1].isalpha() and self._is_known(word)
                         and not self.vocab.complete(word))
        if following and not word_done:
            self._set_ghost(rest, text, self._ghost_source)
        else:
            # personal n-gram: finishing the word from the context + a certain phrase continuation
            self._set_ghost(self.vocab.predict(text), text, "local")
        # AI only if no longer ghost is already being followed (cost) and there is enough text
        # no AI after sentence-ending punctuation (? ! .): there the model tends to answer the question
        # instead of continuing it (2026-10-13: "…adatokkal? ⟨Igen, de ellenőrizd…⟩")
        ended = text.rstrip().endswith(("?", "!", "."))
        if (mode == "ai" and self.cfg["mode"] == "api" and len(text.strip()) >= COMPLETE_MIN_CHARS
                and not ended and not (following and len(self.edit.ghost()) > 3)):
            self.ctimer.start(COMPLETE_PAUSE_MS)

    def _start_completion(self) -> None:
        text, cfg, seq = self.edit.toPlainText(), dict(self.cfg), self._cseq
        title = self._mode().title
        w = Worker(seq, lambda: completer.llm_complete(text, cfg, title))
        self._workers.add(w)
        w.done.connect(lambda s, res, err, w=w, text=text: self._completion_done(w, s, res, err, text))
        w.start()

    def _completion_done(self, w: Worker, seq: int, res, err: str, text: str) -> None:
        self._workers.discard(w)
        # only if no further typing happened meanwhile and the cursor is still at the end; no error shown
        if err or not res or seq != self._cseq or self.edit.toPlainText() != text:
            return
        if self.edit.textCursor().atEnd():
            self._set_ghost(res, text, "ai")

    def _accept_ghost(self, whole: bool) -> None:
        ghost = self.edit.ghost()
        part = ghost if whole else (re.match(r"\s*\S+", ghost) or re.match(r".*", ghost)).group(0)
        cur = self.edit.textCursor()
        cur.movePosition(QTextCursor.End)
        cur.insertText(part)                   # textChanged → the remaining ghost stays (following)
        self.edit.setTextCursor(cur)
        if self._deep_text:                    # an accepted prediction does not start an expensive round
            self._deep_text = (self._deep_text + part).strip()
        if self._session is not None:
            self._session.setdefault("completions", []).append(
                {"chars": len(part), "whole": whole, "source": self._ghost_source,
                 "t": time.strftime("%H:%M:%S")})

    def _edit_tooltip(self, pos: int) -> str:
        """Tooltip for a highlighted suggestion (at the hovered position), for the mode without the bubble."""
        for e in self._edits:
            if e["op"] == "replace" and e["cur"].selectionStart() <= pos <= e["cur"].selectionEnd():
                label = _category(e["category"])
                return f"{_change_text(e)}\n{label}: {e['reason']}\nTab ✓   Shift+Tab ✕"
        return ""

    def _cursor_moved(self) -> None:
        """Click into another highlighted part: it becomes the active suggestion."""
        pos = self.edit.textCursor().position()
        for i, e in enumerate(self._edits):
            if e["op"] == "replace" and e["cur"].selectionStart() <= pos <= e["cur"].selectionEnd():
                if i != self._active:
                    self._active = i
                    self._render_fixes()
                return

    def _accept_active(self) -> None:
        if self._edits:
            self._accept_edit(self._edits[self._active])

    def _reject_active(self) -> None:
        if self._edits:
            self._reject_edit(self._edits[self._active])

    # -- skill / agent / command suggestions ------------------------------------------------
    def _refresh_rec(self) -> None:
        """After the short typing pause: an installed item that fits the prompt (local, under a ms)."""
        text = self.edit.toPlainText().strip()
        rec = None
        # after an acceptance there are no more suggestions for this prompt (on claude.ai the request
        # sentence's words would otherwise trigger another, chained suggestion)
        if self.cfg.get("recommend_tools", True) and text and not self._rec_done:
            surface = recommender.surface_of(self._target)
            if surface:
                try:
                    cands = recommender.candidates(tools_catalog.cached(),
                                                   vault.load_tool_notes(self.cfg["vault_path"]))
                    rec = recommender.recommend(text, cands, surface, self._rec_skip)
                except Exception:        # noqa: BLE001 – a supplementary feature must not stop scoring
                    rec = None
        self._rec = rec
        self._render_rec()

    def _render_rec(self) -> None:
        rec = self._rec
        if rec:
            self.rec_line.setText(t("rec_line", label=rec.label, why=recommender.why(rec)))
        self.rec_line.setVisible(rec is not None)
        self._update_rec_active()

    def _update_rec_active(self) -> None:
        """Highlighted while there is a suggestion (Ctrl+Space always accepts it)."""
        active = bool(self._rec)
        if self.rec_line.property("active") is not active:
            self.rec_line.setProperty("active", active)
            self.rec_line.style().unpolish(self.rec_line)
            self.rec_line.style().polish(self.rec_line)

    def _accept_rec(self) -> None:
        """Insert at the start of the prompt (Ctrl+Z undoes it); not a substantive change."""
        rec, self._rec = self._rec, None
        if rec is None:
            return
        prefix = recommender.insert_text("", rec, rec.surface, self._lang or "")
        if self._discreet == "ghost":
            self._rec = rec                    # it stays until the insertion succeeds
            self._change_field("prepend", prefix, lambda: self._rec_inserted(rec))
            return
        self._rec_skip.add(rec.id)
        self._rec_done = True
        cur = QTextCursor(self.edit.document())
        cur.movePosition(QTextCursor.Start)
        cur.insertText(prefix)
        if self._deep_text:       # our own change does not start an expensive round
            self._deep_text = prefix + self._deep_text
        self._render_rec()

    def _reject_rec(self) -> None:
        if self._rec:
            self._rec_skip.add(self._rec.id)
        self._rec = None
        self._render_rec()

    def _accept_edit(self, e: dict) -> None:
        """Replaces with the stored cursor, so Ctrl+Z undoes it, and exactly the highlighted
        instance is replaced even if the same text occurs several times."""
        if self._discreet == "ghost":
            self._accept_in_field(e)
            return
        if e in self._edits:
            self._edits.remove(e)
        if not self._edit_valid(e):
            self._render_fixes()
            return
        if e["op"] == "replace":
            e["cur"].insertText(e["replace"])
        else:
            cur = QTextCursor(self.edit.document())
            cur.movePosition(QTextCursor.End)
            cur.insertText(("\n" if self.edit.toPlainText().strip() else "") + e["replace"])
        if self._deep_text:       # our own change is not a substantive change
            self._deep_text = (analyzer.apply_edit(self._deep_text, e) or self._deep_text).strip()
        self._log(journal.add_edit, self._ensure_session(), self._edits_level, e, "elfogadva")
        self._render_fixes()
        self.cheer.emit()
        self.edit.setFocus()
        if self._discreet and not self._edits:
            self.hide()

    def _reject_edit(self, e: dict) -> None:
        if e in self._edits:
            self._edits.remove(e)
        s = self._ensure_session()
        s.setdefault("rejected_fix", []).append([e["find"], e["replace"]])
        self._log(journal.add_edit, s, self._edits_level, e, "elvetve")
        self._render_fixes()
        self.edit.setFocus()

    # -- modes and fix level --------------------------------------------
    def _mode(self) -> modes.Mode:
        mid = self.cfg.get("prompt_mode", modes.GENERAL)
        return next((m for m in self._modes if m.id == mid), self._modes[0])

    def _fill_modes(self) -> None:
        self.mode_combo.blockSignals(True)
        self.mode_combo.clear()
        for m in self._modes:
            self.mode_combo.addItem(f"{m.icon} {self._mode_title(m)}", m.id)
            first = next((ln for ln in m.text.splitlines() if ln.strip() and not ln.startswith("#")), "")
            self.mode_combo.setItemData(self.mode_combo.count() - 1, i18n.mode_desc(m.id, first),
                                        Qt.ToolTipRole)
        idx = self.mode_combo.findData(self.cfg.get("prompt_mode", modes.GENERAL))
        self.mode_combo.setCurrentIndex(max(idx, 0))
        self.mode_combo.blockSignals(False)

    def _refresh_modes(self) -> None:
        fresh = modes.load(self.cfg["vault_path"])
        if [(m.id, m.title, m.icon, m.text) for m in fresh] != \
                [(m.id, m.title, m.icon, m.text) for m in self._modes]:
            self._modes = fresh
            self._fill_modes()

    def _select_mode(self, mode_id: str, auto: bool = False) -> None:
        """auto=True: the program chose it (project card, surface), not the user;
        then it is not remembered as the surface's mode."""
        idx = self.mode_combo.findData(mode_id)
        if idx >= 0 and idx != self.mode_combo.currentIndex():
            self._auto_mode = auto
            try:
                self.mode_combo.setCurrentIndex(idx)   # → _mode_changed
            finally:
                self._auto_mode = False

    def _mode_changed(self, _idx: int) -> None:
        self.cfg["prompt_mode"] = self.mode_combo.currentData()
        if not self._auto_mode:
            self._mode_src = "user"
            if self._target:            # surface profile: the manual choice is kept for this surface
                self._remember_target_mode(self._target)
        config.save(self.cfg)
        self._rerun_soon()

    def _level_changed(self, _idx: int) -> None:
        self.cfg["fix_level"] = self.level_combo.currentData()
        config.save(self.cfg)
        if not self.cfg["fix_level"]:
            self._edits = []
            self._render_fixes()
        self._rerun_soon()

    def _rerun_soon(self) -> None:
        if len(self.edit.toPlainText().strip()) >= self.cfg["min_chars"]:
            self._seq += 1          # the results of calls running with the old setting are stale
            self._deep_seq += 1
            self.timer.start(200)
            self._deep_requested = True      # one timer: several quick changes start a single round
            self.deep_timer.start(200)

    @property
    def _answers(self) -> dict[str, str]:
        """Question → answer (for the log and the rewrite), together with those filled from the context."""
        out = {}
        for q in self._qs:
            if q["mindegy"]:
                out[q["question"]] = MINDEGY
            elif a := _answer_of(q):
                out[q["question"]] = a
        for f in self._filled:
            if f["on"]:
                out[f["question"]] = f"{f['answer']} (forrás: {f['source'] or 'kontextus'})"
        return out

    def _show_questions(self) -> None:
        if self._guided:              # one by one, in the step bar (_render_guide)
            self.questions.hide()
            self.q_toggle.hide()
            self._refresh_guide()
            return
        while self.q_lay.count():
            item = self.q_lay.takeAt(0)
            if item.widget():
                item.widget().hide()          # deleteLater deletes only in the next round
                item.widget().deleteLater()
        if self._filled:
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(3)
            v.addWidget(QLabel(t("filled_label")))
            chips = QWidget()
            row = FlowLayout(chips, spacing=5)
            for f in self._filled:
                b = QPushButton(f"{f['question']} {f['answer']}", checkable=True)
                b.setChecked(f["on"])
                b.setToolTip(t("source", src=f["source"] or t("context")))
                b.toggled.connect(lambda on, f=f: f.__setitem__("on", on))
                row.addWidget(b)
            v.addWidget(chips)
            self.q_lay.addWidget(box)
        for q in self._qs:
            self.q_lay.addWidget(self._question_widget(q))
        # visible only when expanded; collapsed, the row shows the count
        self.questions.setVisible(bool(self._qs or self._filled) and self.q_toggle.isChecked())
        self._update_q_toggle()
        self._relayout()

    def _question_widget(self, q: dict) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        lab = QLabel(objectName="q")
        lab.setWordWrap(True)
        if q.get("why"):
            lab.setToolTip(t("why_ask", why=q["why"]))
        v.addWidget(lab)
        opts = QWidget()
        row = FlowLayout(opts, spacing=5)
        buttons: list[QPushButton] = []
        for opt in q["options"]:
            b = QPushButton(opt, checkable=True)
            b.setChecked(opt in q["sel"])
            b.setToolTip(opt)
            buttons.append(b)
            row.addWidget(b)
        if q["multi"] and len(q["options"]) > 1:
            all_btn = QPushButton(t("all"))
            row.addWidget(all_btn)
        else:
            all_btn = None
        skip = QPushButton(t("skip"), checkable=True)
        skip.setChecked(q["mindegy"])
        skip.setToolTip(t("skip_tip"))
        row.addWidget(skip)
        v.addWidget(opts)
        own = QLineEdit(q["own"], placeholderText=t("own_ph")
                        + (t("own_ph_multi") if q["multi"] else ""))
        v.addWidget(own)

        def refresh() -> None:
            mark = "✓ " if _is_answered(q) else ""
            hint = (f'  <span style="color:{theme.current()["hint_rich"]}">{t("multi_hint")}</span>'
                    if q["multi"] else "")
            lab.setText(f"{mark}{html.escape(q['question'])}{hint}")
            for b in buttons:
                b.blockSignals(True)
                b.setChecked(b.text() in q["sel"])
                b.blockSignals(False)
            skip.blockSignals(True)
            skip.setChecked(q["mindegy"])
            skip.blockSignals(False)
            self._update_q_toggle()        # the row also shows the number answered

        def pick(opt: str, checked: bool) -> None:
            q["mindegy"] = False
            if q["multi"]:
                q["sel"] = [o for o in q["options"] if (o in q["sel"] or o == opt)
                            and not (o == opt and not checked)]
            else:
                q["sel"] = [opt] if checked else []
                q["own"] = ""
                own.clear()
            refresh()

        def pick_all() -> None:
            q["mindegy"] = False
            q["sel"] = list(q["options"])
            refresh()

        def pick_skip(checked: bool) -> None:
            q["mindegy"] = checked
            if checked:
                q["sel"], q["own"] = [], ""
                own.clear()
            refresh()

        def typed(text: str) -> None:
            q["own"] = text.strip()
            if q["own"]:
                q["mindegy"] = False
                if not q["multi"]:
                    q["sel"] = []
            refresh()

        for b in buttons:
            b.clicked.connect(lambda checked, o=b.text(): pick(o, checked))
        if all_btn:
            all_btn.clicked.connect(pick_all)
        skip.clicked.connect(pick_skip)
        own.textEdited.connect(typed)
        refresh()
        return box

    # -- rewrite --------------------------------------------------------
    def _start_rewrite(self) -> None:
        text = self.edit.toPlainText().strip()
        if not text:
            return
        cfg, answers = dict(self.cfg), dict(self._answers)
        self._log(journal.add_answers, self._ensure_session(), answers)
        answers = {q: a for q, a in answers.items() if a != MINDEGY}
        self.timer.stop()
        self.deep_timer.stop()        # no new questions and suggestions during the rewrite
        self.rewrite_btn.setEnabled(False)
        self._set_status(t("rewriting"))
        project, mode, prefs = self._project, self._mode_text(), self.learner.preference_text()
        language = lang.detect(text)           # the rewrite is in the user's original language
        notes = self._vault_block(text)
        self._run(lambda: analyzer.rewrite_and_score(
            text, answers, vault.load_bank(cfg["vault_path"]), cfg,
            _with_notes(_with_prefs(vault.load_context(cfg["vault_path"], project), prefs), notes),
            mode, language),
            self._rewrite_done)

    # -- project context -------------------------------------------------
    def set_project(self, project: str) -> None:
        """The active Claude project (the tracker reads it from the title bar). The button shows
        whether it already has a card in the vault."""
        if project == self._project and self.proj_btn.isHidden() != bool(project):
            return
        if project != self._project:
            self._reset_notes()                # another project: other notes
        self._project = project
        if project:
            try:
                has_card = vault.project_card(self.cfg["vault_path"], project).exists()
            except OSError:
                has_card = False
            self.proj_btn.setText(f"📁 {project}" + ("" if has_card else " +"))
            self.proj_btn.setToolTip(t("proj_open_tip") if has_card else t("proj_new_tip"))
            # the project card's `pb_mod:` field is the project's default mode
            if (pm := modes.project_mode(self.cfg["vault_path"], project)) and \
                    pm != self.cfg.get("prompt_mode") and self.mode_combo.findData(pm) >= 0:
                self._select_mode(pm, auto=True)
                self._mode_src = "project"
                self._set_status(t("mode_by_project", mode=self._mode_title()))
        # on the Saved tab the parent (help_actions) hides it; here only its own state matters
        self.proj_btn.setText(self.proj_btn.text()[:22] + ("…" if len(self.proj_btn.text()) > 22 else ""))
        self.proj_btn.setVisible(bool(project))
        self._relayout()

    def _open_project_card(self) -> None:
        if not self._project:
            return
        try:
            path = vault.create_project_card(self.cfg["vault_path"], self._project)
        except OSError as exc:
            self._set_status(t("card_error", err=exc))
            return
        self.proj_btn.setText(f"📁 {self._project}")
        QDesktopServices.openUrl(QUrl("obsidian://open?path=" + urllib.parse.quote(str(path))))

    def _rewrite_done(self, res, err: str) -> None:
        self.rewrite_btn.setEnabled(True)
        if err:
            self._set_status(f"⚠ {err}")
            return
        self._improved, self._after = res["text"], res["after"]
        self._improved_for = self.edit.toPlainText().strip()
        rewrite = {
            "text": res["text"], "answers": dict(self._answers),
            "score_after": res["after"]["score"] if res["after"] else None,
            "scores_after": res["after"]["scores"] if res["after"] else None,
            "truncated": bool(res.get("truncated")),   # the answer stopped at the length limit
            "accepted": None}    # None = undecided (typed on / sent it as is)
        s = self._ensure_session()
        s["rewrites"].append(rewrite)
        self._vault_log_rewrite(s, self.edit.toPlainText().strip(), rewrite)
        th = theme.current()
        self.preview.setHtml(analyzer.diff_html(self.edit.toPlainText().strip(), res["text"],
                                                th["diff_del"], th["diff_ins_bg"], th["diff_ins_fg"]))
        self.preview.show()
        self.pv_row.show()
        self._render_guide()
        self._grow(relayout=False)
        if self._after and self._scores:
            self._render_scores(self._scores, self._after)
            note = t("score_before_after")
        else:
            note = t("score_na") if self._scores else ""
        if res.get("truncated"):
            note = t("rewrite_truncated") + " " + note
        self._set_status(t("diff_note", note=note))
        self._relayout()

    def _mark_rewrite(self, accepted: bool) -> None:
        if self._session and self._session["rewrites"]:
            self._session["rewrites"][-1]["accepted"] = accepted

    def _reject_improved(self) -> None:
        self._mark_rewrite(False)
        self._improved_for = ""
        self._hide_preview()
        if self._discreet:
            self.hide()

    def _use_improved(self) -> None:
        if self._discreet == "ghost":
            self._use_in_field()
            return
        self._mark_rewrite(True)
        after = self._after
        self._suppress = True
        self.edit.setPlainText(self._improved)
        self._suppress = False
        self._hide_preview()
        self._scores = after             # the score of the inserted text is the new baseline
        self._reset_suggestions(keep_scores=True)
        self._render_scores(self._scores)
        self._set_status(t("improved_in"))
        self.edit.setFocus()
        if self._discreet:
            self._improved_for = ""
            self.hide()

    def _hide_preview(self) -> None:
        if self.preview.isVisible():
            self.preview.hide()
            self.pv_row.hide()
            self._after = None
            self._render_scores(self._scores)   # back to the before state (relayouts)
            self._render_guide()

    # -- "Ghost only": the app's own field, mirrored in the hidden editor -----------------
    def _set_discreet(self, kind: str) -> None:
        """Into or out of "Ghost only": the editor's own draft is put aside and comes back."""
        if kind == self._discreet:
            return
        was, self._discreet = self._discreet, kind
        self._asked = False
        if kind == "ghost":
            self._stash = self.edit.toPlainText()
            self._session = None
            self._put_mirror("")
        elif was == "ghost":
            if kind != "cover":                 # there it may still turn up in the conversation
                self._settle_gone(sent=False)
            self._drop_mirror()
            self._view = ""
            stash, self._stash = self._stash, ""
            if stash:
                self.edit.setPlainText(stash)   # analysed again, like typed text
                self.edit.moveCursor(QTextCursor.MoveOperation.End)
        if was and not kind:
            for w in (self.fix_list, self.answers_btn, self.page_saved):
                w.hide()
            for w in (self.page_help, self.edit):
                w.show()
            self._view = ""
            self.fb_bar.setVisible(bool(self._pending))
            self._render_suggestions()

    # -- "Chameleon": the editor lies on the app's field ----------------------------------
    def aside(self) -> bool:
        return self._aside

    def set_aside(self, on: bool) -> None:
        """The cover steps aside (the app's field has its own text, or its colour cannot be matched) and
        everything works as in "Ghost only"; or it comes back."""
        if theme.discreet() != "cover" or on == self._aside:
            return
        self._aside = on
        self._set_discreet("ghost" if on else "cover")
        self._grow()
        self._relayout()

    def set_cover_room(self, height: int) -> None:
        if height != self._cover_room:
            self._cover_room = height
            self._grow()

    def _dock_edit(self, cover: bool) -> None:
        """The editor's home: the cover's window, or the card."""
        inside = self.edit.parent() is self.cover_win
        if cover and not inside:
            self.cover_win.take(self.edit)
            self._style_cover()
        elif not cover and inside:
            self.cover_win.hide()
            self.edit.setFont(QFont())
            self.edit.setMinimumWidth(0)
            self.edit.setMaximumWidth(16777215)
            self.edit.document().setDocumentMargin(4)
            lay = self.page_help.layout()
            lay.insertWidget(lay.indexOf(self.rec_line), self.edit)
        self._set_hint()

    def _set_hint(self) -> None:
        """The empty editor's hint; in the cover the app's own one shows through instead."""
        self.edit.setPlaceholderText("" if self.edit.parent() is self.cover_win else t("placeholder", hint=t("hint", app=self._app())))

    def _style_cover(self) -> None:
        th = theme.current()
        if self.cover_win.look:
            self.cover_win.set_look(self.cover_win.look, th["selection"], th["selection_text"])
        if self.cover_tip:
            self.cover_tip.setStyleSheet(theme.style_sheet(th))

    def merge_typed(self, text: str, pos: int) -> None:
        """Keys that still reached the app's field while the keyboard was changing hands."""
        cur = QTextCursor(self.edit.document())
        cur.setPosition(min(pos, len(self.edit.toPlainText())))
        cur.insertText(text)

    def _cover_key(self, event) -> bool | None:
        """Keys in the cover: Enter sends, and what belongs to the app goes to the app.
        None: the key goes on as in the other appearances."""
        key, mods, text = event.key(), event.modifiers() & ~Qt.KeypadModifier, event.text()
        ctrl, alt = bool(mods & Qt.ControlModifier), bool(mods & Qt.AltModifier)
        empty = self.edit.document().isEmpty()
        if key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta, Qt.Key_CapsLock):
            return None
        if ctrl and alt or text and text.isprintable() and not ctrl and not alt:     # AltGr types characters
            now = time.monotonic()
            if empty and (text in ("/", "@") or now < self._handing):   # the app's own command and file lists;
                self._handing = now + HANDING_S                         # letters typed right after go there too
                self.pass_key.emit((), text)
                return True
            return None
        if key in (Qt.Key_Return, Qt.Key_Enter) and not ctrl and not alt and not empty:
            if mods & Qt.ShiftModifier:
                self.edit.insertPlainText("\n")
                self.edit.ensureCursorVisible()
            else:
                self._submit(send=True)
            return True
        ours = key in (Qt.Key_F5, Qt.Key_Backspace, Qt.Key_Delete)
        if ctrl:
            ours = ours or key in COVER_CTRL_KEYS
            if key == Qt.Key_V:
                clip = QGuiApplication.clipboard().mimeData()
                ours = clip is None or clip.hasText() or not (clip.hasImage() or clip.hasUrls())
        elif alt:
            ours = self.suggestions_shown() and int(Qt.Key_1) <= int(key) <= int(Qt.Key_9)
        elif not empty:
            ours = ours or not int(Qt.Key_F1) <= int(key) <= int(Qt.Key_F24)
        if ours:
            return None
        vk = event.nativeVirtualKey()
        if vk and not event.isAutoRepeat():
            held = [v for on, v in ((ctrl, 0x11), (alt, 0x12), (bool(mods & Qt.ShiftModifier), 0x10)) if on]
            self.pass_key.emit((*held, vk), "")
        return True

    def _put_mirror(self, text: str) -> None:
        self._suppress = True
        self.edit.setPlainText(text)
        self._suppress = False
        if not text:
            self.timer.stop()
            self.deep_timer.stop()
            self._seq += 1
            self._reset_suggestions()

    def _drop_mirror(self) -> None:
        self._session = None
        self._applying, self._to_append = None, []
        self._field_key = ""
        self._put_mirror("")

    def set_field(self, key: str, text: str) -> None:
        """The text in the app's own field (from the tracker, whenever it changes)."""
        if self._discreet != "ghost":
            return
        if key != self._field_key:              # another window: its own prompt
            self._settle_gone(sent=False)
            self._drop_mirror()
            self._field_key = key
        old = self.edit.toPlainText()
        if text == old or self._applying:       # our own change: on_replaced brings the result
            return
        if not text.strip() and old.strip() and self._session is not None:
            # sent or deleted? The conversation tells (note_conversation); until then it is kept
            self._settle_gone(sent=False)
            self._log(journal.add_answers, self._session, self._answers)
            self._gone = {"text": old.strip(), "session": self._session, "scores": self._scores}
            self._session = None
            self._gone_timer.start(GONE_S * 1000)
        self.edit.setPlainText(text)            # → _on_text, as if it were typed
        if self._view != "saved" and self.isVisible():
            self.hide()                         # the card belonged to the earlier text

    def note_conversation(self, tail: str) -> None:
        """The end of the conversation: does it show the text that has just left the field?"""
        if self._gone and " ".join(self._gone["text"].split())[-80:] in " ".join(tail.split()):
            self._settle_gone(sent=True)

    def _settle_gone(self, sent: bool) -> None:
        gone, self._gone = self._gone, None
        self._gone_timer.stop()
        if not gone:
            return
        s, text = gone["session"], gone["text"]
        s.update(self._session_meta(text))
        if sent:
            self.sent.emit(text)
            self._log(journal.finish, s, "send", text, gone["scores"])
            self.vocab.add_text(text)
            self.learner.refresh()
            self._vault_log(s)
            self.set_pending(s)
        elif s["analyses"]:
            self._log(journal.finish, s, "abandon", "", None)
            self._vault_log(s)

    def _change_field(self, op: str, text: str, done, find: str = "") -> None:
        """One change at a time in the app's own field; `done` runs only if it succeeded."""
        if self._applying:
            return
        self._applying = done
        self._set_status(t("gm_replacing"))
        self.replace_field.emit(fieldreader.Replace(self.edit.toPlainText(), op, text, find))

    def on_replaced(self, ok: bool, message: str, text: object) -> None:
        done, self._applying = self._applying, None
        if done is None:
            return
        self._set_status("")
        if not ok:
            self._to_append = []
            if self.isVisible():
                self._set_status(message)
            else:
                self.notice.emit(message)
            return
        if isinstance(text, str):
            self._adopt(text)
        done()
        self._pump_answers()

    def _adopt(self, text: str) -> None:
        """The field after our own change: the remaining suggestions stay where their text still is."""
        rest = self._edits
        self._put_mirror(text)
        self._update_lang(text)
        self._edits = []
        for e in rest:
            if e["op"] == "append":
                if e["replace"] not in text:
                    self._edits.append(e)
            elif (i := text.find(e["find"])) >= 0:
                cur = QTextCursor(self.edit.document())
                cur.setPosition(i)
                cur.setPosition(i + len(e["find"]), QTextCursor.KeepAnchor)
                self._edits.append({**e, "cur": cur})
        self._seq += 1
        if len(text.strip()) >= self.cfg["min_chars"]:
            self.timer.start(self.cfg["pause_ms"])      # only the score; questions wait for the menu
        self._render_fixes()

    def _accept_in_field(self, e: dict) -> None:
        text = e["replace"]
        if e["op"] != "replace" and self.edit.toPlainText().strip():
            text = "\n" + text

        def done() -> None:
            same = (e["op"], e["find"], e["replace"])
            self._edits = [x for x in self._edits if (x["op"], x["find"], x["replace"]) != same]
            if self._deep_text:                # our own change is not a substantive change
                self._deep_text = (analyzer.apply_edit(self._deep_text, e) or self._deep_text).strip()
            self._log(journal.add_edit, self._ensure_session(), self._edits_level, e, "elfogadva")
            self._render_fixes()
            self.cheer.emit()
            if not self._edits:
                self.hide()
            self._relayout()
        self._change_field("replace" if e["op"] == "replace" else "append", text, done, e["find"])

    def _use_in_field(self) -> None:
        improved, after = self._improved, self._after

        def done() -> None:
            self._mark_rewrite(True)
            self._improved_for = ""
            self.timer.stop()                  # the rewrite came with its own score
            self._hide_preview()
            self._reset_suggestions(keep_scores=True)
            self._scores, self._after = after, None
            self._render_scores(after)
            self.hide()
        self._change_field("all", improved, done)

    def _field_taken(self, text: str, suggestion: bool = False) -> None:
        """A saved prompt or a next-prompt suggestion is in the field."""
        if suggestion:
            self._suggestions = []
            self.timer.stop()                  # nothing runs until the user types (as in the panel)
            self._session = journal.new_session(self.cfg["mode"])
            self._session["suggestion"] = {"text": text, "edited": False}
            self.cheer.emit()
        else:
            self._ensure_session()
        self.hide()

    def _rec_inserted(self, rec) -> None:
        self._rec_skip.add(rec.id)
        self._rec, self._rec_done = None, True

    def _add_answers(self) -> None:
        """The answers as sentences at the end of the prompt, each one once."""
        for q in self._qs:
            if _is_answered(q) and not q["mindegy"] and not q.get("added"):
                q["added"] = True
                self._commit_answer(q)

    def _pump_answers(self) -> None:
        """Sentences that became ready together go in as one change."""
        if self._to_append and not self._applying and not self._answer_jobs:
            text, self._to_append = " ".join(self._to_append), []
            old = self.edit.toPlainText()
            self._change_field("append", ("" if not old or old[-1].isspace() else " ") + text, self._relayout)

    # -- "Ghost only": the menu and the card above the ghost ---------------------------------
    def build_ghost_menu(self) -> QMenu:
        """Everything the panel's buttons do. Opening it asks for the questions and suggestions."""
        has = bool(self.edit.toPlainText().strip())
        self._refresh_modes()                   # the modes can be edited in Obsidian
        self._asked = True
        self._maybe_deep()
        menu = QMenu(self)
        menu.setStyleSheet(theme.menu_sheet(theme.current()))   # not the system's light or dark look
        menu.setToolTipsVisible(True)
        if self.suggestions_shown():
            for i, it in enumerate(self._suggestions):
                text = it["text"] if len(it["text"]) <= 70 else it["text"][:69] + "…"
                act = menu.addAction(text.replace("&", "&&"), lambda i=i: self._accept_suggestion(i))
                act.setToolTip(t("gm_next"))
            menu.addSeparator()

        def entry(name: str, on: bool, count: int = 0, value: str = "") -> None:
            label = t("gm_" + name) + (f" ({count})" if count else "") + (f"\t{value}" if value else "")
            menu.addAction(label, lambda: self.show_view(name)).setEnabled(on)
        entry("rewrite", has and self.rewrite_btn.isEnabled())
        entry("fixes", has, len(self._edits))
        entry("questions", has, sum(1 for q in self._qs if not _is_answered(q)))
        entry("score", bool(self._scores), value=str(self._scores["score"]) if self._scores else "")
        if self._rec:
            menu.addAction(t("gm_tool", label=self._rec.label), self._accept_rec).setToolTip(
                recommender.why(self._rec))
        menu.addSeparator()
        self._combo_menu(menu, t("gm_mode"), self.mode_combo)
        self._combo_menu(menu, t("g_level"), self.level_combo)
        if self._project:
            menu.addAction(self.proj_btn.text(), self._open_project_card)
        menu.addSeparator()
        menu.addAction(t("g_saved"), lambda: self.show_view("saved"))
        menu.addAction(t("gm_save"), self._save_prompt).setEnabled(has)
        if self._pending:
            rate = menu.addMenu(t("gm_rate"))
            for key in journal.RATINGS:
                rate.addAction(t("rate_" + key), lambda k=key: self._rate(k))
            rate.addAction(t("not_now"), lambda: self._rate(None))
        menu.addSeparator()
        menu.addAction(t("settings"), self._open_settings)
        return menu

    def show_view(self, name: str) -> None:
        """Opens one card (see VIEWS) above the ghost."""
        self._view = name
        self._set_status("")
        if name == "saved":
            self._reload_saved()
            self._set_status(t("gm_saved_hint"))
        elif name == "rewrite" and not self._rewrite_ready():
            self._start_rewrite()
        self._sync_view()
        self.want_card.emit()
        if name == "saved":
            self.search.setFocus()

    def _rewrite_ready(self) -> bool:
        """A finished rewrite of exactly this text: opening the card again costs nothing."""
        return bool(self._improved_for) and self._improved_for == self.edit.toPlainText().strip()

    def _fill_fix_list(self) -> None:
        dim = theme.current()["hint_rich"]
        self.fix_list.set_rows(
            [(SuggestionBubble._change_html(e["find"], e["replace"], dim) if e["op"] == "replace"
              else f"+ <b>{html.escape(e['replace'])}</b>", f"{_category(e['category'])}: {e['reason']}")
             for e in self._edits], t("accept_tip"), t("reject_tip"))

    def _sync_view(self) -> None:
        """"Ghost only" shows just the open card's part, whatever the shared code has shown."""
        if not self._discreet:
            return
        v = self._view
        ready = v == "rewrite" and self._rewrite_ready()
        shown = {self.page_help: v != "saved", self.page_saved: v == "saved",
                 self.fix_list: v == "fixes" and bool(self._edits),
                 self.questions: v == "questions" and bool(self._qs or self._filled),
                 self.answers_btn: v == "questions" and bool(self._qs),
                 self.score_view: (v == "score" and bool(self._scores)) or (ready and bool(self._after)),
                 self.preview: ready, self.pv_row: ready}
        for w in (self.q_toggle, self.sugg_box, self.rec_line, self.fb_bar, self.bottom):
            shown[w] = False
        if self.edit.parent() is not self.cover_win:
            shown[self.edit] = False
        for w, on in shown.items():
            if w.isHidden() == on:
                w.setVisible(on)
        note = self.status.text()
        if note in (t("analyzing"), t("gm_no_fixes"), t("gm_no_questions")):
            note = ""                           # these follow the state, they are not messages
        if not note and v in ("fixes", "questions"):
            if not (self._edits if v == "fixes" else self._qs or self._filled):
                note = t("analyzing") if self._deep_busy else t("gm_no_" + v)
        self.status.setText(note)
        if self.status.isHidden() == bool(note):
            self.status.setVisible(bool(note))

    def keyPressEvent(self, event) -> None:
        if self._discreet and event.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        # a click elsewhere closes the card; our own paste takes the focus too, but the card stays then
        if event.type() == QEvent.ActivationChange and getattr(self, "_discreet", "") \
                and self.isVisible() and not self.isActiveWindow() and not self._applying:
            self.hide()

    # -- saved prompts -----------------------------------------------
    def _save_prompt(self) -> None:
        text = self.edit.toPlainText().strip()
        if not text:
            self._set_status(t("nothing_to_save"))
            return
        try:
            path = saved.save(self.cfg["vault_path"], text,
                              self._scores["score"] if self._scores else None)
        except OSError as exc:
            self._set_status(t("save_failed", err=exc))
            if self._discreet:
                self.notice.emit(t("save_failed", err=exc))
            return
        self._ensure_session()["saved"] = True
        self._set_status(t("saved_as", name=path.name))
        self.saved_prompt.emit(path)

    def _reload_saved(self) -> None:
        """The manually saved prompts (vault) and the earlier prompts (local log: sent, pasted,
        rewritten…) in one list; manual saving is not required."""
        try:
            manual = saved.list_all(self.cfg["vault_path"])
        except OSError as exc:
            manual = []
            self._set_status(t("folder_unreadable", err=exc))
        self._saved_items = history.merged(manual)
        self._fill_saved()

    def _fill_saved(self) -> None:
        needle = self.search.text().strip().lower()
        self.saved_list.clear()
        items, hidden = self._saved_items, 0
        if not needle:
            # suggestions: only those related to the current prompt, by relevance; for an empty or
            # very short prompt (None) all; the search still searches all of them
            ranked = relevance.rank(self.edit.toPlainText(), [f"{s.title}\n{s.body}" for s in items])
            if ranked is not None:
                ranked = ranked[:SUGGEST_MAX]          # only the most useful ones (at equal scores the newer one)
                hidden = len(items) - len(ranked)
                items = [items[i] for i, _score in ranked]
        for s in items:
            if needle and needle not in s.title.lower() and needle not in s.body.lower():
                continue
            preview = " ".join(s.body.split())[:90]
            item = QListWidgetItem(f"{s.title}\n{preview}")
            item.setData(Qt.UserRole, s.body)
            item.setToolTip(s.body[:600])
            self.saved_list.addItem(item)
        if hidden:
            info = QListWidgetItem(t("saved_hidden", n=hidden) if items else t("saved_none_related"))
            info.setFlags(Qt.NoItemFlags)     # information line: not selectable, does not load
            self.saved_list.addItem(info)
        if self.saved_list.count() == 0:
            self.saved_list.addItem(QListWidgetItem(
                t("no_match") if needle else t("no_saved")))

    def _load_saved(self, item: QListWidgetItem) -> None:
        body = item.data(Qt.UserRole)
        if not body:
            return
        if self._discreet == "ghost":
            self._change_field("all", body, lambda: self._field_taken(body))
            return
        if not self._discreet:
            self._show_tab(0)
        self.edit.setPlainText(body)    # also starts an analysis
        self.edit.setFocus()
        if self._discreet:
            self.edit.moveCursor(QTextCursor.MoveOperation.End)
            self.hide()

    def _paste_saved(self, item: QListWidgetItem) -> None:
        body = item.data(Qt.UserRole)
        if body and not self._discreet:            # there the first click has already inserted it
            self._submit(send=False, text=body, from_saved=True)

    def _open_settings(self) -> None:
        self._settings = SettingsDialog(self.cfg, self.apply_theme, self.apply_dark)
        self._settings.exec()
        self.settings_saved.emit()
        if not self.cfg.get("fix_spelling", True):     # the spelling suggestions already highlighted go too
            self._edits = [e for e in self._edits if e["category"] != "helyesiras"]
            self._render_fixes()
        if theme.current_id() != theme.resolve(self.cfg.get("panel_theme")) or \
                theme.is_dark() != bool(self.cfg.get("dark_mode", False)):
            theme.set_dark(self.cfg.get("dark_mode", False))
            self.apply_theme(self.cfg.get("panel_theme"))   # closed without saving: back to the previous one
        if self.cfg.get("ui_lang", "en") != i18n.current():
            i18n.set_language(self.cfg["ui_lang"])
            self.retranslate()
            self.language_changed.emit()
        self._place_tip()                  # turning the bubble on/off takes effect immediately
        self.activateWindow()


class Controller:
    def __init__(self, tracker: ClaudeTracker, cfg: dict) -> None:
        self.tracker, self.cfg = tracker, cfg
        self.panel = InputPanel(tracker.deliver, cfg)
        self.bubble = Bubble(self.toggle_panel, cfg)
        self._discreet = theme.discreet()
        self._hiding = False                    # _hide_all: the panel hides but stays wanted
        self.glow = EdgeGlow()
        self.toast = Toast()
        self.panel_wanted = False
        self.state = State()
        self.watcher = WindowWatcher(self.apply, self._move_end)
        # while resizing, re-measure after a short quiet period following the estimated position
        self.settle = QTimer(singleShot=True)
        self.settle.timeout.connect(tracker.remeasure)
        tracker.changed.connect(self.on_state)
        tracker.delivered.connect(self.on_delivered)
        self.panel.resized.connect(self.apply)
        # "Ghost only": the app's own field → the panel's mirror, and our changes back
        tracker.field.connect(self._on_field)
        tracker.replaced.connect(self.panel.on_replaced)
        self.panel.replace_field.connect(tracker.replace)
        self.panel.notice.connect(lambda msg: self.toast.notify("Prompt Buddy", msg))
        self.panel.want_card.connect(self._show_card)
        # "Chameleon": the cover over the app's field
        self._field = ("", "")                  # the app's own field: (window key, text)
        self._grab = (0.0, 0)                   # when we took the keyboard, and our cursor then
        self._merged = ""                       # what we have taken over from the app's field since then
        self._grab_fails = 0
        self._no_grab = 0.0                     # not before this time
        self._sent_text = ("", 0.0)             # the text just sent, until when the app may still show it
        tracker.focused.connect(self._field_focused)
        self.panel.pass_key.connect(self._pass_key)
        self._cover_timer = QTimer()
        self._cover_timer.setInterval(COVER_TICK_MS)
        self._cover_timer.timeout.connect(self._cover_tick)
        self._menu: QMenu | None = None
        self._menu_closed = 0.0
        self.panel.saved_prompt.connect(self._saved)
        self.panel.feedback_pending.connect(self.bubble.set_pending)
        self.panel.language_changed.connect(lambda: self.bubble.set_pending(self.bubble._pending))
        self.panel.level_changed.connect(self.glow.set_level)
        self.panel.cheer.connect(self.bubble.hop)
        self.panel.score_value.connect(self.bubble.set_score)
        self.panel.thinking.connect(self.bubble.set_thinking)
        self.panel.empty_submit.connect(lambda: self.bubble.react("freak"))
        self.panel.visible_changed.connect(self._panel_visible)
        self.panel.edit.textChanged.connect(self.bubble.touch)
        self.panel.sent.connect(self._sent)
        self.panel.theme_changed.connect(self._theme_changed)
        try:
            self.panel.set_pending(journal.pending_feedback())
        except OSError:
            pass
        # next-prompt suggestions: the tracker reads the end of the conversation
        self.answers = nextprompt.AnswerWatcher()
        self._now = time.monotonic
        self._conv_key = ""
        self._sugg_tail = ""                    # the answer the shown suggestions were made for
        self._last_tail = ""                    # the end of the conversation read last
        # the last suggestions per window with the answer they belong to: a passing glitch (window
        # minimised or restored, a half-drawn read, another window for a moment) clears the panel,
        # and the same answer read again brings them back without a new call
        self._sugg_kept: OrderedDict[str, tuple[str, list]] = OrderedDict()
        self._sugg_workers: set[Worker] = set()
        tracker.conversation.connect(self._on_conversation)
        self.panel.sent.connect(self.answers.sent)
        self.panel.settings_saved.connect(self._settings_saved)
        tracker.set_reading(nextprompt.enabled(cfg))
        self._start_kind()
        QGuiApplication.instance().applicationStateChanged.connect(self._app_state)

    def _panel_visible(self, visible: bool) -> None:
        """The panel hid itself (sent, Esc, empty box): it is no longer wanted, and the ghost goes
        back to the input box. Hidden by _hide_all (the app in the background), it stays wanted."""
        if not visible and not self._hiding:
            self.panel_wanted = False
            self._give_back()
        QTimer.singleShot(0, self.apply)
        QTimer.singleShot(0, self._hold_ghost)

    def _sent(self, _text: str) -> None:
        if self.bubble._score >= 70:
            self.bubble.react("flip")

    def _theme_changed(self) -> None:
        self.bubble.apply_theme()
        self.glow.update()
        self.toast.apply_theme()
        kind = theme.discreet()
        if kind != self._discreet:
            self._discreet = kind
            self._start_kind()
            self.panel_wanted = False           # the panel and the card are opened differently
            self.apply()

    # -- "Chameleon": our text box on the app's field -------------------------------------
    def _start_kind(self) -> None:
        kind = theme.discreet()
        self._field = ("", "")
        self.tracker.set_field_reading(bool(kind))
        self.tracker.set_covering(kind == "cover")
        if kind == "cover":
            self._cover_timer.start()
        else:
            self._cover_timer.stop()
            theme.set_tone(None)

    def _covered(self) -> bool:
        """Our text box is in use (it may be hidden while the app is in the background)."""
        return theme.discreet() == "cover" and not self.panel.aside()

    def _cover_rects(self):
        """(text line, box) in physical px at the window's present place, or None."""
        st = self.state
        win = window_rect(st.hwnd) if st.hwnd else None
        box = project_input(st, win)
        text = project_text(st, win) if st.text else None
        if not (st.visible and box and text):
            return None
        # a very low window cuts the box off: nothing of ours may lie outside the app
        return (text, box) if win[1] <= text[1] and text[3] <= win[3] else None

    def _read_look(self) -> chameleon.Look | None:
        """The box's colours, read beside our own windows. The earlier look if too little is visible."""
        rects = self._cover_rects()
        if rects is None:
            return None
        left, top, right, bottom = rects[1]
        w, h = right - left, bottom - top
        pixels = grab_screen(left, top, w, h)
        if not pixels:
            return None
        skip = []
        for own in (self.panel.cover_win, self.panel, self.panel.cover_tip, self.bubble, self._menu):
            if own is not None and own.isVisible() and not (own is self.panel.cover_win and not own.filled()):
                r = frame_rect(int(own.winId()))
                if r:
                    skip.append(QRect(r[0] - left, r[1] - top, r[2] - r[0], r[3] - r[1]))
        return chameleon.look_of(pixels, w, h, skip)

    def _busy_elsewhere(self) -> bool:
        return bool(self.panel.isVisible() or (self._menu and self._menu.isVisible())
                    or QApplication.activeModalWidget() or QApplication.activePopupWidget())

    def _cover_tick(self) -> None:
        """Keeps the cover's colour, steps aside when it would show or hide the wrong thing, and comes back."""
        p = self.panel
        if not self.state.visible or self.state.popup or p._delivering:
            return
        look, empty = self._read_look(), p.edit.document().isEmpty()
        if look and look != p.cover_win.look:
            p.cover_win.look = look
            if theme.set_tone(look.dark):
                p.apply_theme(theme.current_id())           # the cards and the menu follow the app
            else:
                p._style_cover()
        key, text = self._field
        here = key == f"{self.state.target}:{self.state.hwnd}"
        if self._covered():
            if empty and (look is None or (here and text.strip() and time.monotonic() > self._sent_text[1])):
                self._step_aside()
        elif look and here and not text.strip() and self._cover_rects() and not p._applying \
                and not self._busy_elsewhere():
            p.set_aside(False)
            self.apply()

    def _step_aside(self) -> None:
        self.panel.set_aside(True)
        self.apply()
        if self._field[0]:
            self.panel.set_field(*self._field)
        self._give_back()

    def _on_field(self, key: str, text: str) -> None:
        """The text in the app's own field."""
        self._field = (key, text)
        if not self._covered():
            self.panel.set_field(key, text)
            return
        now = time.monotonic()
        sent, until = self._sent_text
        if not text.strip() or self.panel._delivering or (now < until and _same_words(text, sent)):
            return
        if now - self._grab[0] < MERGE_S and not self.panel.edit.document().isEmpty():
            # sending replaces the app's field, so nothing doubles there
            new = text[len(self._merged):] if text.startswith(self._merged) else ""
            self.panel.merge_typed(new, self._grab[1] + len(self._merged))
            self._merged = text
            return
        self._step_aside()

    def _field_focused(self, _key: str, text: str) -> None:
        """The app's own field has the keyboard: if it is empty, our text box takes over."""
        now, cover = time.monotonic(), self.panel.cover_win
        if not self._covered() or self.state.popup or not cover.isVisible() or text.strip() or now < self._no_grab \
                or self.panel._delivering or self._busy_elsewhere() or keys_held():
            return
        self._grab, self._merged = (now, self.panel.edit.textCursor().position()), ""
        self._focus_cover()
        if foreground_is(int(cover.winId())):
            self._grab_fails = 0
            return
        self._grab_fails += 1
        if self._grab_fails >= GRAB_TRIES:
            self._grab_fails, self._no_grab = 0, now + GRAB_REST_S

    def _focus_cover(self) -> None:
        cover = self.panel.cover_win
        set_foreground(int(cover.winId()))
        cover.activateWindow()
        self.panel.edit.setFocus()

    def _pass_key(self, vks: tuple, char: str) -> None:
        """A key that belongs to the app: its window comes to the front and gets it."""
        self._no_grab = time.monotonic() + PASS_REST_S
        set_foreground(self.state.hwnd)
        end = time.monotonic() + 0.15           # Windows needs a moment to bring it to the front
        while self._grab[0] and not foreground_is(self.state.hwnd) and time.monotonic() < end:
            time.sleep(0.005)
        if self._grab[0] and foreground_is(self.state.hwnd):    # its field had the keyboard before us, so it
            if char:                                            # has it again: at once, before the next key
                type_char(char)
            else:
                key_combo(*vks)
        else:
            self.tracker.pass_key(PassKey(tuple(vks), char))

    def _show_card(self) -> None:
        self.panel_wanted = True
        self.apply()
        self.panel.raise_()
        self.panel.activateWindow()

    def _hold_ghost(self) -> None:
        """"Ghost only": the ghost stands still as long as its menu or a card is open, however that closes."""
        self.bubble.set_held(bool(theme.discreet()) and (
            self.panel.isVisible() or (self._menu is not None and self._menu.isVisible())))

    def _give_back(self) -> None:
        """"Ghost only": after the menu or a card the keyboard goes back to the chat app, so typing goes on."""
        def back() -> None:
            if theme.discreet() and self.state.hwnd and not self.panel.isVisible() \
                    and not QApplication.activeModalWidget() and not QApplication.activePopupWidget() \
                    and QGuiApplication.applicationState() == Qt.ApplicationActive:
                if self._covered() and self.panel.cover_win.isVisible():
                    self._focus_cover()
                else:
                    set_foreground(self.state.hwnd)
        QTimer.singleShot(60, back)

    def _app_state(self, state) -> None:
        if state != Qt.ApplicationActive and self._menu and self._menu.isVisible():
            self._menu.close()                  # a click in another app closes the ghost's menu

    def _ghost_menu(self) -> None:
        """"Ghost only": a click on the ghost opens the menu above it, or closes what is open."""
        if self.panel.isVisible():
            self.panel.hide()
            return
        if time.monotonic() - self._menu_closed < MENU_REOPEN_S:    # this click has just closed it
            return
        if self._menu:
            self._menu.deleteLater()
        menu = self._menu = self.panel.build_ghost_menu()
        menu.aboutToHide.connect(lambda: setattr(self, "_menu_closed", time.monotonic()))
        menu.aboutToHide.connect(self._give_back)
        # a round later: the menu is hidden by then, and a card opened from it is already there
        menu.aboutToHide.connect(lambda: QTimer.singleShot(0, self._hold_ghost))
        self.bubble.set_suggest(False)
        g = self.bubble.ghost_global_rect()
        menu.popup(QPoint(round(g.left()), round(g.top()) - menu.sizeHint().height() - 4))
        self._hold_ghost()
        set_foreground(int(menu.winId()))

    def toggle_panel(self) -> None:
        if theme.discreet():
            self._ghost_menu()
            return
        self.panel_wanted = not self.panel_wanted
        self.apply()
        if self.panel_wanted:
            self.bubble.set_suggest(False)      # seen: the suggestions are in the panel
            self.panel.open()

    # -- next-prompt suggestions ---------------------------------------------
    def _on_conversation(self, key: str, tail: str, busy: bool) -> None:
        """The tracker read the end of the conversation (about once a second)."""
        if key != self._conv_key:
            self._conv_key = key
            self._clear_suggestions()           # another window or chat
        elif self._sugg_tail and not nextprompt.same_answer(self._sugg_tail, tail):
            self._clear_suggestions()           # a new answer is being written
        self._last_tail = tail
        self.panel.note_conversation(tail)
        kept = self._sugg_kept.get(key)
        if (kept and not busy and not self.panel._suggestions
                and nextprompt.same_answer(kept[0], tail)):
            self._sugg_tail = tail
            self.panel.set_suggestions(kept[1])
        fired = self.answers.feed(key, tail, busy, self._now())
        if fired is None or not nextprompt.enabled(self.cfg):
            return
        cfg, mode = dict(self.cfg), self.panel._mode_text()
        try:
            context = vault.load_context(cfg["vault_path"], self.panel._project)
            context = _with_notes(context, vault_reader.block_for(cfg, fired[-2000:], self.panel._project)[0])
        except OSError:
            context = ""
        examples = nextprompt.style_examples()
        w = Worker(0, lambda: nextprompt.run(fired, cfg, self.answers, mode, context, examples))
        self._sugg_workers.add(w)
        w.done.connect(lambda _s, res, _e, w=w, key=key, tail=fired: self._suggested(w, key, tail, res))
        w.start()

    def _suggested(self, w: Worker, key: str, tail: str, items) -> None:
        self._sugg_workers.discard(w)
        # a late result: the user has moved on to another chat or a new answer meanwhile
        if not items or key != self._conv_key or not nextprompt.same_answer(self._last_tail, tail):
            return
        self._sugg_tail = tail
        self._sugg_kept[key] = (tail, list(items))
        self._sugg_kept.move_to_end(key)
        while len(self._sugg_kept) > SUGG_KEPT_MAX:
            self._sugg_kept.popitem(last=False)
        self.panel.set_suggestions(items)
        if not self.panel.isVisible():
            self.bubble.set_suggest(True)

    def _clear_suggestions(self) -> None:
        self._sugg_tail = ""
        self.panel.clear_suggestions()
        self.bubble.set_suggest(False)

    def _settings_saved(self) -> None:
        """A new key or switch: suggestions may run again (a fatal error paused them)."""
        self.answers.resume()
        self.bubble.apply_settings(self.cfg)
        on = nextprompt.enabled(self.cfg)
        self.tracker.set_reading(on)
        if not on:
            self._clear_suggestions()
            self._sugg_kept.clear()

    def on_delivered(self, ok: bool, message: str) -> None:
        job = self.panel._delivering
        if ok and job and job[1]:
            self._sent_text = (job[0], time.monotonic() + SENT_S)
            self._field = (self._field[0], "")
        self.panel.on_delivered(ok, message)
        if not ok and self._covered():
            self._focus_cover()
        if ok:
            self.panel_wanted = False

    def on_state(self, st: State) -> None:
        self.state = st
        self.watcher.watch(st.pid, st.hwnd)
        self.panel.set_project(st.project)
        self.panel.set_target(st.target)
        self.apply()

    def _move_end(self) -> None:
        self.tracker.remeasure()

    def _saved(self, path) -> None:
        def open_in_obsidian() -> None:
            QDesktopServices.openUrl(QUrl("obsidian://open?path=" + urllib.parse.quote(str(path))))
        self.toast.notify("Prompt Buddy", t("toast_saved", name=path.stem, saved=path.parent.name),
                          t("open_obsidian"), open_in_obsidian)

    def _hide_all(self) -> None:
        self.bubble.hide()
        self.panel.cover_win.hide()
        self.panel._place_cover_tip()
        self._hiding = True
        try:
            self.panel.hide()
        finally:
            self._hiding = False
        self.glow.hide()

    def apply(self) -> None:
        st = self.state
        win = window_rect(st.hwnd) if st.hwnd else None
        if win is not None and st.measured_win is not None and \
                (win[2] - win[0], win[3] - win[1]) != (st.measured_win[2] - st.measured_win[0],
                                                       st.measured_win[3] - st.measured_win[1]):
            self.settle.start(RESIZE_SETTLE_MS)
        inp = project_input(st, win)
        if not st.visible or inp is None:
            # Claude in the background / tray: hide everything, the typed text is kept
            self._hide_all()
            return
        left, top, right, bottom = inp
        lx, ly = to_logical(left, top)
        rx, by = to_logical(right, bottom)
        if self.cfg.get("edge_glow", True) and not theme.discreet():
            # around the visible frame (GetWindowRect includes the invisible border too)
            fr = frame_rect(st.hwnd) or win
            wl, wt = to_logical(fr[0], fr[1])
            wr, wb = to_logical(fr[2], fr[3])
            screen = QGuiApplication.screenAt(QPoint(int((wl + wr) / 2), int((wt + wb) / 2)))
            screen = screen or QGuiApplication.primaryScreen()
            self.glow.place(wl, wt, wr - wl, wb - wt,
                            QRectF(screen.availableGeometry()) if screen else None)
            if not self.glow.isVisible():
                fade_in(self.glow, 400)
        else:
            self.glow.hide()
        grown = self._place_cover()             # how far our text box reaches above the app's box
        ly -= grown
        if theme.discreet():
            if self.panel_wanted:
                self.panel.place_card(int(min(CARD_MAX_W, rx - lx)))
                bottom_y = int(ly - self.bubble.ghost_rect().height()) - 6
                top = (QGuiApplication.screenAt(QPoint(int(lx), int(by))) or
                       QGuiApplication.primaryScreen()).availableGeometry().top()
                self.panel.move(int(lx) - PANEL_PAD,
                                max(top - PANEL_PAD, bottom_y + PANEL_PAD - self.panel.height()))
                if not self.panel.isVisible():
                    self.panel.show()
                    self.panel._do_relayout()
                    self.panel._relayout()
            else:
                self.panel.hide()
        elif self.panel_wanted:
            # the card's left/right/bottom edges = the edges of Claude's box; with content it grows upwards
            self.panel.cover(int(rx - lx), int(by - ly))
            self.panel.move(int(lx) - PANEL_PAD, int(by) + PANEL_PAD - self.panel.height())
            if not self.panel.isVisible():
                self.panel.open()
        else:
            self.panel.hide()
        # the ghost: on the card while the panel is open, else on the input box's top edge
        if self.panel.isVisible() and not theme.discreet():
            self.bubble.set_anchor(*self.panel.card_anchor(), True)
        else:
            self.bubble.set_anchor(lx, rx, ly, False)
        if st.popup:                            # the ghost makes way for the app's open menu as well
            self.bubble.hide()
            return
        if not self.bubble.isVisible():
            fade_in(self.bubble)
        self.bubble.raise_()


    def _place_cover(self) -> int:
        cover, rects = self.panel.cover_win, self._cover_rects() if self._covered() else None
        if rects is None or cover.look is None or self.state.popup:
            if cover.isVisible():
                cover.hide()
                self.panel._place_cover_tip()
            return 0
        text, box = (QRectF(*to_logical(r[0], r[1]), 0, 0) for r in rects)
        for rect, r in zip((text, box), rects):
            rect.setRight(to_logical(r[2], r[3])[0])
            rect.setBottom(to_logical(r[2], r[3])[1])
        screen = QGuiApplication.screenAt(text.center().toPoint()) or QGuiApplication.primaryScreen()
        line = self.panel.edit.fontMetrics().lineSpacing()      # the first line lies inside the app's box
        self.panel.set_cover_room(int(box.top() - screen.availableGeometry().top()) + line)
        cover.place(text, box, self.state.font or ("Segoe UI", 11.0))
        if not cover.isVisible():
            cover.show()
        self.panel._place_cover_tip()
        return cover.grown()


def _same_words(a: str, b: str) -> bool:
    return "".join(a.split()) == "".join(b.split())


def make_tray(app: QApplication, controller: Controller) -> QSystemTrayIcon:
    """Tray icon: so there is always a way to the settings and to quit."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    paint_ghost(p, QRectF(-14, -14, 92, 92), False, 0, 0)
    p.end()
    tray = QSystemTrayIcon(QIcon(pix), app)
    tray.setToolTip("Prompt Buddy")
    menu = QMenu()
    act_settings = menu.addAction(t("settings"), controller.panel._open_settings)

    def weekly_now() -> None:
        try:
            path = weekly.write(controller.cfg["vault_path"])
        except OSError as exc:
            controller.toast.notify("Prompt Buddy", t("weekly_failed", err=exc))
            return
        QDesktopServices.openUrl(QUrl("obsidian://open?path=" + urllib.parse.quote(str(path))))

    act_weekly = menu.addAction(t("weekly"), weekly_now)
    menu.addSeparator()
    act_quit = menu.addAction(t("quit"), app.quit)

    def retranslate() -> None:
        act_settings.setText(t("settings"))
        act_weekly.setText(t("weekly"))
        act_quit.setText(t("quit"))
    controller.panel.language_changed.connect(retranslate)

    def restyle() -> None:
        menu.setStyleSheet(theme.menu_sheet(theme.current()) if theme.is_dark() else "")
    controller.panel.theme_changed.connect(restyle)
    restyle()
    tray.setContextMenu(menu)
    tray._menu = menu   # the menu's lifetime is tied to the tray
    tray.show()
    return tray


def start_tool_keywords(cfg: dict) -> None:
    """C) automatic keywords for skills missing from the note: on a background thread, if enabled."""
    if cfg.get("recommend_auto_keywords") and cfg.get("mode") == "api":
        threading.Thread(target=analyzer.fill_tool_keywords, args=(dict(cfg),), daemon=True).start()


def main() -> int:
    app = QApplication(sys.argv)
    cfg = config.load()
    i18n.set_language(cfg.get("ui_lang", "en"))
    try:
        vault.ensure(cfg["vault_path"])
    except OSError as exc:
        print(t("vault_unavailable", err=exc), flush=True)
    # We only have tool windows (bubble, panel); without this, when the Settings window
    # closes, Qt would treat it as "last window closed" and quit.
    app.setQuitOnLastWindowClosed(False)
    # only one instance at a time (e.g. a double click on the desktop icon)
    config.CFG_DIR.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(config.CFG_DIR / "app.lock"))
    lock.setStaleLockTime(0)          # Qt recognises an orphaned lock after a crash by the PID
    if not lock.tryLock(100):
        print(t("already_running"), flush=True)
        return 0
    # importing the SDK and building the client takes ~1-2 s: in advance, in the background, not at the first analysis
    threading.Thread(target=analyzer.warm_up, daemon=True).start()

    def last_week() -> None:        # last week's summary, if it does not exist yet
        try:
            weekly.ensure_last_week(cfg["vault_path"])
        except OSError:
            pass
    threading.Thread(target=last_week, daemon=True).start()
    start_tool_keywords(cfg)
    tracker = ClaudeTracker(os.getpid(), debug="--debug" in sys.argv)
    controller = Controller(tracker, cfg)  # noqa: F841 – must be kept alive
    tray = make_tray(app, controller)      # noqa: F841 – must be kept alive
    if "--debug" in sys.argv:
        tracker.changed.connect(lambda s: print(s, flush=True))
        tracker.delivered.connect(lambda ok, m: print("deliver:", ok, m, flush=True))
    tracker.start()
    # on quit the unsent prompt left in the panel is saved too; Windows
    # sign-out/shutdown arrives with the commitDataRequest signal (before quitting)
    app.aboutToQuit.connect(controller.panel.flush_on_exit)
    app.commitDataRequest.connect(lambda _manager: controller.panel.flush_on_exit())
    app.aboutToQuit.connect(tracker.stop)
    # Ctrl+C in the terminal: under Qt's event loop Python only handles the signal
    # when it gets control back now and then, so an empty timer "wakes it up"
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(300)
    app.aboutToQuit.connect(controller.watcher.unwatch)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
