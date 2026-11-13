"""Prompt Buddy – beviteli buborék a Claude desktop beviteli mezője fölött."""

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

# a uiautomation már beállítja a DPI-módot, a Qt saját próbálkozása felesleges zaj
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.window=false")

from PySide6.QtCore import (QEvent, QLockFile, QPoint, QRect, QRectF, Qt, QThread, QTimer,
                            QUrl, QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QGuiApplication, QIcon, QPainter,
                           QPixmap, QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPlainTextEdit, QPushButton,
                               QSystemTrayIcon, QTextBrowser, QTextEdit, QToolTip,
                               QVBoxLayout, QWidget)

import analyzer
import completer
import config
import guide
import history
import i18n
import jev_client
import journal
import lang
import modes
import weekly
from learner import Learner
import promptlog
import recommender
import relevance
import saved
import theme
import tools_catalog
import usage
import vault
from flowlayout import FlowLayout
from glass import CardFrame, EdgeGlow, GhostMark, Toast, fade_in, glow_effect, paint_ghost
from guidecard import GuideBar, ScoreChip, SpeechBubble
from i18n import t
from scoreview import ScoreView
from tracker import ClaudeTracker, State, frame_rect, project_input, window_rect
from winevents import WindowWatcher
from winutil import reduced_motion

ORB = 52            # a gömb-widget mérete (a gömb + a fénye)
GAP = 6             # távolság a beviteli mezőtől
PANEL_PAD = 14      # a panel átlátszó széle, ebben fénylik a keret
RESIZE_SETTLE_MS = 150
HOP_MS = 320         # a szellem ugrása javuló pontszámnál és elfogadott javaslatnál
RED, AMBER, GREEN = "#ff7b7b", "#e6c35c", "#7fd99a"   # a natív beállítás-ablak és a pötty színei


class SuggestionBubble(QFrame):
    """Az aktív javaslat buboréka a kiemelt rész alatt (iPhone-javító mintára):
    a javasolt csere, a sorszám, és Tab ✓ / Shift+Tab ✕ (egérrel a két gomb)."""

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
        """Csak a változás kiemelve: a változatlan eleje és vége halványan, egy szóra
        rövidítve, a régi rész áthúzva, az új félkövéren (2026-11-12: a teljes cserét
        félkövéren mutatva a javaslat a felhasználó saját szövegének látszott)."""
        p = analyzer.edit_parts(find, replace)
        if not p["old"].strip() and not p["new"].strip():      # csak szóköz változik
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


COMPLETE_PAUSE_MS = 350      # gépelési szünet az AI-folytatás előtt (Haiku ~1 mp)
# A drága kör (kérdések + kék javaslatok) ritkábban fut, mint a pontozás: 2026-11-12-ig minden
# 1 mp-es szünet után újraindult, és a fizetett hívások kb. kétharmadának eredményét a következő
# leütés eldobta. Most hosszabb szünet után, és csak érdemi változásnál (substantive_change).
DEEP_PAUSE_MS = 2500
DEEP_MIN_WORDS = 8           # ennyi új vagy megváltozott szó már érdemi változás
COMPLETE_MIN_CHARS = 8       # ennyi szöveg alatt nem kérünk AI-folytatást
DOUBLE_TAB_S = 0.4           # két Tab ennyin belül = a teljes javaslat elfogadása
SUGGEST_MAX = 10             # a Mentett fül ennyi kapcsolódó promptot ajánl az aktuálishoz
GUIDE_SETTLE_MS = 120        # gépelés közben a lépés-sáv ennyit vár, hogy ne villogjon
PERCH_SIZE = 30              # a kártya tetején ülő szellem mérete
PERCH_TOP = 32               # a panel felső széle fölötte, hogy a szellem ne vágódjon le

MINDEGY = "(mindegy)"   # a felhasználó szerint a kérdés nem számít: naplózzuk, de nem írjuk át vele


def _provider_tip(res: dict) -> str:
    """A pontszám súgója: ki pontozta, mennyi idő alatt (és az összevetés / visszaesés adatai)."""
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


# mondathatár: írásjel UTÁN szóköz vagy sortörés (a "v3.5" tizedes pontja nem az)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")


def _sentences(text: str) -> int:
    return sum(1 for s in _SENTENCE_SPLIT.split(text) if re.search(r"[^\W_]", s))


def substantive_change(old: str, new: str) -> bool:
    """Érdemi-e a változás a legutóbbi drága kör szövegéhez képest: legalább DEEP_MIN_WORDS
    új vagy megváltozott szó, vagy új mondat. Elírás javítása, írásjel, szóköz nem az."""
    if not old.strip():
        return bool(new.strip())
    a, b = old.lower().split(), new.lower().split()
    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in
                  difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal")
    return changed >= DEEP_MIN_WORDS or _sentences(new) > _sentences(old)


def _elided(text: str, last: bool) -> str:
    """A változatlan szövegrész egy szóra rövidítve: a vége ("…funkció") vagy az eleje."""
    words = text.split()
    if not words:
        return ""
    more = "…" if len(words) > 1 else ""
    return more + words[-1] if last else words[0] + more


def _change_text(e: dict) -> str:
    """A javaslat egysoros, sima szöveges alakja a lépés-sávhoz és az egér alatti súgóhoz:
    csak a változás, mint a buborékban ("…funkció + [fájl/modul neve]", "müködik → működik")."""
    if e["op"] != "replace":
        return f"+ {e['replace']} {t('at_end')}"
    p = analyzer.edit_parts(e["find"], e["replace"])
    old, new = p["old"].strip(), p["new"].strip()
    if not old and not new:                                   # csak szóköz változik
        return f"→ {e['replace']}"
    if old and new:
        return f"{old} → {new}"
    if old:
        return f"– {old}"
    head = _elided(p["head"], True)
    return f"{head} + {new}" if head else f"+ {new} {_elided(p['tail'], False)}".rstrip()


def _category(cat: str) -> str:
    """Egy javítás-kategória megjelenített neve a felület nyelvén (ismeretlennél maga az azonosító)."""
    label = t("cat_" + cat)
    return cat if label == "cat_" + cat else label


def _with_prefs(context: str, prefs: str) -> str:
    """A kontextuskártyák után a naplóból tanult szokások (ha vannak)."""
    return f"{context}\n\n{prefs}" if prefs else context


def _answer_of(q: dict) -> str:
    """Egy kérdés válasza: a kijelölt opciók és a saját válasz, pontosvesszővel."""
    return "; ".join(q["sel"] + ([q["own"]] if q["own"] else []))


def _is_answered(q: dict) -> bool:
    return bool(q["mindegy"] or q["sel"] or q["own"])


def to_logical(x: int, y: int) -> tuple[float, float]:
    """Fizikai pixel -> Qt logikai pixel a pont szerinti képernyő skálájával."""
    screen = QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
    dpr = screen.devicePixelRatio()
    return x / dpr, y / dpr


class Worker(QThread):
    """Háttérszál az API-hívásokhoz; a seq alapján a Panel eldobja az elavult választ."""

    done = Signal(int, object, str)   # (seq, eredmény, hibaüzenet)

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
    def __init__(self, on_click) -> None:
        super().__init__()
        self._on_click = on_click
        self._hover = False
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(ORB, ORB)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Prompt Buddy")
        self._tick = 0
        self._pending = False
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._step)
        self._anim.start(80)
        self._hop_y = 0.0
        self._hop = QVariantAnimation(self)
        self._hop.setDuration(HOP_MS)
        self._hop.setStartValue(0.0)
        self._hop.setEndValue(1.0)
        self._hop.valueChanged.connect(self._hop_step)

    def hop(self) -> None:
        """Rövid ugrás: a pontszám javult, vagy elfogadott egy javaslatot."""
        if self.isVisible() and not reduced_motion():
            self._hop.stop()
            self._hop.start()

    def _hop_step(self, v: float) -> None:
        self._hop_y = -6 * math.sin(math.pi * v)
        self.update()

    def _step(self) -> None:
        if self.isVisible():
            self._tick += 1
            self.update()

    def set_pending(self, pending: bool) -> None:
        """Kis jelzőpötty: visszajelzésre vár az előző elküldött prompt."""
        self._pending = pending
        self.setToolTip(t("bubble_pending") if pending else "Prompt Buddy")
        self.update()

    def paintEvent(self, _event) -> None:
        bob = 1.5 * math.sin(self._tick / 6) + self._hop_y   # lassú lebegés + ugrás
        phase = (self._tick // 5) % 2                 # hullámzó szoknya
        p = QPainter(self)
        paint_ghost(p, QRectF(self.rect()), self._hover, phase, bob)
        if self._pending:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(AMBER))
            p.drawEllipse(QRectF(ORB - 17, 9, 8, 8))

    def enterEvent(self, _event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, _event) -> None:
        self._on_click()


class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, on_theme=None, on_dark=None) -> None:
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle(t("settings_title"))
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setMinimumWidth(480)
        form = QFormLayout(self)
        self.theme_combo = QComboBox()
        for theme_id in theme.ORDER:
            self.theme_combo.addItem(t("theme_" + theme_id), theme_id)
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(theme.resolve(cfg.get("panel_theme")))))
        self.theme_combo.setToolTip(t("s_theme_tip"))
        if on_theme:     # élő előnézet; a bezárás mentés nélkül visszaállítja (lásd _open_settings)
            self.theme_combo.currentIndexChanged.connect(
                lambda _i: on_theme(self.theme_combo.currentData()))
        self.theme_combo.currentIndexChanged.connect(lambda _i: self._restyle())
        self.dark = QComboBox()
        self.dark.addItem(t("off"), False)
        self.dark.addItem(t("on"), True)
        self.dark.setCurrentIndex(1 if cfg.get("dark_mode", False) else 0)
        self.dark.setToolTip(t("s_dark_tip"))
        if on_dark:      # ugyanúgy élő előnézet, mint a témaválasztó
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
        self.key = QLineEdit(echoMode=QLineEdit.Password)
        self.key.setPlaceholderText(t("s_key_set") if config.get_api_key() else "sk-ant-…")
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
        # pontozás szolgáltatója: Haiku 4.5 (bevált) vagy Jev (TypeSafe, ~150 ms) vagy mindkettő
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
        save = QPushButton(t("save"))
        save.clicked.connect(self._save)
        form.addRow(t("ui_lang"), self.ui_lang)
        form.addRow(t("s_theme"), self.theme_combo)
        form.addRow(t("s_dark"), self.dark)
        form.addRow(t("s_mode"), self.mode)
        form.addRow(t("s_key"), self.key)
        form.addRow(t("s_provider"), self.provider)
        form.addRow(t("s_jev_key"), self.jev_key)
        form.addRow(self.jev_test, self.jev_status)
        form.addRow(t("s_vault"), self.vault)
        form.addRow(t("s_glow"), self.glow)
        form.addRow(t("s_vault_log"), self.vault_log)
        form.addRow(t("s_complete"), self.complete)
        form.addRow(t("s_bubble"), self.bubble)
        form.addRow(t("s_spelling"), self.spelling)
        form.addRow(t("s_recommend"), self.recommend)
        form.addRow(t("s_auto_keywords"), self.auto_keywords)
        form.addRow(QLabel(t("s_key_note")))
        form.addRow(t("s_log"), self._stats_label())
        form.addRow(t("s_usage"), self._usage_label())
        open_log = QPushButton(t("s_open_log"))
        open_log.clicked.connect(self._open_log)
        form.addRow(open_log)
        form.addRow(save)

    def _restyle(self) -> None:
        self.setStyleSheet(theme.dialog_sheet(theme.current()) if theme.is_dark() else "")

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
        """API-használat hívástípusonként az utolsó 30 napban (usage.py naplója)."""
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
        """Kulcs- és kapcsolatpróba. A még nem mentett kulcsot is kipróbálja (a megadottat
        ideiglenesen használja, mentés nélkül)."""
        typed = self.jev_key.text().strip()
        self.jev_status.setText(t("s_testing"))
        QApplication.processEvents()
        saved_key = config.get_typesafe_key()
        try:
            if typed:
                config.set_typesafe_key(typed)       # a kliens a tárból olvas; hiba esetén visszaállítjuk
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
                return
        elif self.cfg["score_provider"] != "haiku" and not config.get_typesafe_key():
            self.jev_status.setStyleSheet(f"color: {RED};")
            self.jev_status.setText(t("s_jev_needs_key"))
            return
        self.cfg["mode"] = self.mode.currentData()
        self.cfg["ui_lang"] = self.ui_lang.currentData()
        self.cfg["panel_theme"] = self.theme_combo.currentData()
        self.cfg["dark_mode"] = self.dark.currentData()
        self.cfg["vault_path"] = self.vault.text().strip()
        self.cfg["edge_glow"] = self.glow.currentData()
        self.cfg["vault_log"] = self.vault_log.currentData()
        self.cfg["complete_mode"] = self.complete.currentData()
        self.cfg["suggest_bubble"] = self.bubble.currentData()
        self.cfg["fix_spelling"] = self.spelling.currentData()
        self.cfg["recommend_tools"] = self.recommend.currentData()
        turned_on = self.auto_keywords.currentData() and not self.cfg.get("recommend_auto_keywords")
        self.cfg["recommend_auto_keywords"] = self.auto_keywords.currentData()
        if turned_on:              # bekapcsoláskor egyszer, ne csak a következő indításkor
            start_tool_keywords(self.cfg)
        config.save(self.cfg)
        if self.key.text().strip():
            try:
                config.set_api_key(self.key.text().strip())
            except Exception as exc:
                self.key.setText("")
                self.key.setPlaceholderText(t("s_key_save_failed", err=exc))
                return
        try:
            vault.ensure(self.cfg["vault_path"])
        except OSError as exc:
            self.vault.setStyleSheet("border: 1px solid #ff7b7b;")
            self.vault.setToolTip(t("s_vault_missing", err=exc))
            return
        self.accept()


class GhostTextEdit(QPlainTextEdit):
    """Szövegmező halvány "ghost" folytatással a kurzor után (prediktív szöveg).

    A ghost csak rajzolt szöveg, nem része a dokumentumnak; csak akkor látszik, ha a kurzor
    a szöveg végén áll. Az első sor a kurzor után folytatódik, a többi sortöréssel alatta.
    """

    ghost_changed = Signal()     # a panel ilyenkor újraméri a mezőt (a ghost is férjen el)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._ghost = ""
        self.tooltip_for = None    # pozíció -> súgószöveg (kiemelt javaslat), a panel állítja be

    def viewportEvent(self, event) -> bool:
        # kiemelt javaslat fölé víve az egeret: a javasolt csere súgóként (ha a buborék ki van kapcsolva)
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
        """(első sor, maradék, bal szél, jobb szél): az első sorba annyi szó kerül,
        amennyi a kurzor után kifér; a maradék alá, tördelve."""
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
        """Hány sorral nyúlik a ghost a szöveg utolsó sora alá (a mező magasításához,
        hogy a teljes javaslat olvasható legyen)."""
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
    """Két fül: Segéd (beviteli doboz, kérdések, pontozás, javított prompt) és Mentett promptok.

    Ctrl+Enter: küldés; Esc: csak beillesztés a Claude mezőjébe.
    """

    resized = Signal()
    saved_prompt = Signal(object)   # Path
    feedback_pending = Signal(bool)
    language_changed = Signal()     # a felület nyelve megváltozott (⚙): gömb, tálca is frissül
    theme_changed = Signal()        # új téma (⚙): a gömb, a perem és az értesítés is frissül
    level_changed = Signal(float)   # a pontszámból adódó fényerő (0–1) a perem-fényhez
    cheer = Signal()                # javult a pontszám vagy elfogadott egy javaslatot: a szellem ugrik

    def __init__(self, deliver, cfg: dict) -> None:
        super().__init__()
        self._deliver, self.cfg = deliver, cfg
        self._session: dict | None = None      # a napló aktuális munkamenete
        self._delivering: tuple[str, bool, bool] | None = None   # (szöveg, küld, mentettből)
        self._analyzed_text = ""
        self._pending: dict | None = None       # visszajelzésre váró elküldött munkamenet
        self._seq = 0
        self._workers: set[Worker] = set()
        self._suppress = False
        # kérdések állapota: {"id","question","options","multi","why","sel","own","mindegy"}
        self._qs: list[dict] = []
        self._filled: list[dict] = []        # kontextusból kitöltve: {"question","answer","source","on"}
        self._sent_answered: list[str] = []
        self._project = ""                     # az aktív Claude projekt (a fejlécből)
        self._improved = ""
        self._scores: dict | None = None   # a szerkesztőben lévő szöveg pontozása
        self._after: dict | None = None    # a javított prompt pontozása (előnézet alatt)
        self._settings: SettingsDialog | None = None
        self._edits: list[dict] = []           # automatikus javítások (analyzer.autofix) + "cur"
        self._edits_level = 0
        self._active = 0                       # az aktív (erősen kiemelt) javaslat indexe
        self._t0 = 0.0                         # az aktuális elemzés indulása (válaszidő-méréshez)
        self._modes = modes.load(cfg["vault_path"])
        # prediktív szöveg: helyi szókincs (háttérben épül) + AI-folytatás rövid szünet után
        self.learner = Learner()               # naplóból tanult: mit mutasson, mit ne
        self.learner.refresh()
        self.vocab = completer.PhraseModel()   # személyes n-gram (szó- és kifejezés-kiegészítés)
        self._ghost_source = "local"
        self._exit_flushed = False             # a kilépéskori mentés már lefutott-e
        self._lang = ""                        # a prompt felismert nyelve (lang.detect)
        self._target = ""                      # melyik felület fölött vagyunk (tracker Target.name)
        self._mode_src = "user"                # honnan jött a mód: "user" | "project" | "target"
        self._auto_mode = False                # a program váltja a módot (nem jegyezzük meg kézi választásként)
        self._guided = False                   # irányított kártya (a téma dönti el, _apply_card_layout)
        self._tab = 0                          # 0: segéd, 1: mentett promptok
        self._busy = False                     # irányított kártya: fut az elemzés
        self._score_open = False               # irányított kártya: a sávok lenyitva
        self._guide_key: tuple | None = None   # a kirajzolt lépés (csak változáskor mérünk újra)
        self._draft: list[str] = []            # többválasztós kérdés: a Kész előtti kijelölés
        self._answer_jobs: list[dict] = []     # mondattá alakítás alatt álló válaszok
        threading.Thread(target=self.vocab.build, args=(cfg["vault_path"],), daemon=True).start()
        self._cseq = 0                         # a kiegészítés saját sorszáma (elavult eldobása)
        self._ghost_base = ""                  # a szöveg, amelyhez a ghost tartozik
        self._last_tab = 0.0                   # az előző Tab ideje (dupla Tab felismerése)
        self.ctimer = QTimer(self, singleShot=True)
        self.ctimer.timeout.connect(self._start_completion)
        # drága kör (kérdések + javítás): saját időzítő, sorszám és foglaltság
        self.deep_timer = QTimer(self, singleShot=True)
        self.deep_timer.setInterval(DEEP_PAUSE_MS)
        self.deep_timer.timeout.connect(self._maybe_deep)
        self._deep_text = ""                    # a legutóbbi drága kör szövege
        self._deep_analyzed = ""                # ugyanez a naplónak (a kérdések ehhez tartoznak)
        self._deep_seq = 0
        self._deep_busy = 0                    # futó drága hívások száma
        self._deep_pending = False             # futás közben változott: a végén egy pótló kör
        self._deep_force = False
        self._deep_requested = False           # a következő kör kérve is fut (módváltás, válasz-mondat)
        self._score_ms: int | None = None      # a drága kör a pontozás előtt is befejeződhet
        self._deep_t0 = 0.0                    # a drága kör indulása (a válaszidőhöz)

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
        # a Beszélő szellem buboréka a kártya fölött, a szellem mellett kezdődik
        self.speech_row = QWidget()
        sr = QHBoxLayout(self.speech_row)
        sr.setContentsMargins(46, 0, 8, 0)
        self.speech = SpeechBubble()
        sr.addWidget(self.speech, 0)
        sr.addStretch(1)
        self.speech_row.hide()
        outer.addWidget(self.speech_row)
        outer.addWidget(card)
        # A Claude dobozához hasonlóan: szöveg felül, gombsor alul. Minden, ami
        # ezen felül jön (kérdések, pontszám, diff), a szöveg FÖLÉ kerül, így a
        # kártya felfelé nő, az alja pedig mindig pontosan a Claude dobozt fedi.
        lay = self.card_lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 12, 8)
        lay.setSpacing(6)

        # irányított kártya fejléce: szellem, mód, pontszám, további műveletek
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
        self.perch = GhostMark(PERCH_SIZE, self)    # a Beszélő szellem a kártya tetején ül
        self.perch.hide()
        self.cheer.connect(self.head_mark.hop)
        self.cheer.connect(self.perch.hop)

        # a kártya tartalma; a Hajnali keretben ez a fehér lap a kereten belül
        self.inset = QFrame(objectName="inset")
        inset = self.inset_lay = QVBoxLayout(self.inset)
        inset.setContentsMargins(0, 0, 0, 0)
        inset.setSpacing(6)
        lay.addWidget(self.inset)

        # visszajelzés az előző elküldött promptra adott Claude-válaszról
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

        # 1. oldal: segéd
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

        # a kérdések alapból egy lenyitható sor mögött vannak; alapállapotban csak a
        # pontszámok és a javaslatok látszanak
        self.q_toggle = QPushButton(objectName="tab", checkable=True)
        self.q_toggle.setChecked(bool(cfg.get("questions_open", False)))
        self.q_toggle.toggled.connect(self._toggle_questions)
        self.q_toggle.hide()
        ph.addWidget(self.q_toggle, 0, Qt.AlignLeft)
        self._new_q = 0                        # az utolsó elemzés új kérdéseinek száma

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

        ph.addWidget(self.edit)
        # skill-/agent-/parancsajánló: egy sor a mező alatt (Tab: beilleszt, Shift+Tab: elvet)
        self._rec: recommender.Recommendation | None = None
        self._rec_skip: set[str] = set()       # ennél a promptnál elvetett / már beillesztett elemek
        self._rec_done = False                 # ennél a promptnál már elfogadott egy ajánlást
        self.rec_line = QLabel(objectName="toolRec")
        self.rec_line.setWordWrap(True)
        self.rec_line.hide()
        ph.addWidget(self.rec_line)
        self.edit.ghost_changed.connect(self._update_rec_active)
        self.edit.cursorPositionChanged.connect(self._update_rec_active)
        inset.addWidget(self.page_help)
        # a javaslat-buborék a kártyán belül lebeg, az aktív kiemelés alatt (nem layout-elem)
        self.tip = SuggestionBubble(self.card, self._accept_active, self._reject_active)

        # irányított kártya: a következő lépés a szöveg alatt (Beszélő szellem: a buborékban)
        self.guide = GuideBar()
        self.guide.accepted.connect(self._guide_accept)
        self.guide.rejected.connect(self._guide_reject)
        self.guide.picked.connect(self._guide_pick)
        self.guide.typed.connect(self._guide_typed)
        self.guide.finished.connect(self._guide_finish)
        self.guide.hide()
        self.guide_timer = QTimer(self, singleShot=True)
        self.guide_timer.timeout.connect(self._render_guide)

        # 2. oldal: mentett promptok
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

        # alsó gombsor (a Claude doboz + / mikrofon sorának helyén)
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

        # mód (esetre szabott használat) és az automatikus javítás szintje
        self.mode_combo = QComboBox(objectName="modeChip")
        # a gombsorban rövid, a lenyíló listában a teljes név látszik
        self.mode_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mode_combo.setMinimumContentsLength(11)
        self.mode_combo.view().setMinimumWidth(260)
        self._fill_modes()
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.level_combo = QComboBox()
        for lvl in analyzer.LEVELS:
            self.level_combo.addItem("", lvl)      # a feliratot a retranslate adja
        self.level_combo.setCurrentIndex(int(cfg.get("fix_level", 2)))
        self.level_combo.currentIndexChanged.connect(self._level_changed)
        ha.addWidget(self.mode_combo)
        ha.addWidget(self.level_combo)

        # a prompt felismert nyelve (HU / EN / HU+EN): a javaslatok és az átírás ezen készülnek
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
        self._edit_base = 28                   # a Claude doboz méretéből adódó alapmagasság
        # a szövegmező és az előnézet a tartalommal nő (felfelé); csak a képernyő
        # adott hányadánál görget, hogy soha ne legyen rejtett sor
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
        """A felület szövegei a beállított nyelven (indításkor és nyelvváltáskor)."""
        self.score_chip.retranslate()
        self.guide.retranslate()
        self.more_btn.setToolTip(t("g_more"))
        self.back_btn.setText(t("g_back"))
        for key, b in self.rate_btns.items():
            b.setText(t("rate_" + key))
        self.fb_skip.setText(t("not_now"))
        self.edit.setPlaceholderText(t("placeholder", hint=t("hint")))
        self.use_btn.setText(t("use_it"))
        self.keep_btn.setText(t("keep_orig"))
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
        self._fill_modes()
        if self._pending:
            self.set_pending(self._pending)
        self._lang = None                      # a nyelvjelző súgója is újraíródik
        self._update_lang(self.edit.toPlainText())
        self._render_scores(self._scores, self._after)
        if self._qs or self._filled:
            self._show_questions()
        self._render_fixes()
        if self.page_saved.isVisible():
            self._show_tab(1)

    # -- méret ----------------------------------------------------------
    def _relayout(self) -> None:
        QTimer.singleShot(0, self._do_relayout)

    def _do_relayout(self) -> None:
        self._fit()
        self.resized.emit()
        self._place_tip()          # a kiemelés helye a méretváltozással elmozdulhat
        self._place_perch()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_perch()

    def _place_perch(self) -> None:
        card = self.card.geometry()
        self.perch.move(card.left() + 16, card.top() - PERCH_SIZE + 3)
        self.perch.raise_()

    def _fit(self) -> None:
        """Magasság a TÉNYLEGES szélességhez (az adjustSize a sortöréses kérdéseket
        és a sortörő opciókat a sizeHint-szélességgel számolná, és levágná)."""
        lay = self.layout()
        # Elrejtéskor (pl. kérdések visszacsukása) a beágyazott elrendezések a régi, nagyobb
        # heightForWidth értéket gyorsítótárban tartják: mérés előtt mindet érvénytelenítjük.
        for child in self.findChildren(QLayout):
            child.invalidate()
        lay.invalidate()
        # a függő LayoutRequest eseményeket előbb feldolgozzuk, különben a régi méretet mérnénk
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        lay.activate()
        w = self.width()
        h = lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        self.resize(w, max(h, lay.totalMinimumSize().height()))

    def cover(self, width: int, height: int) -> None:
        """Alapállapotban a kártya pontosan a Claude doboz méretű: a szövegmező
        annyi helyet kap, amennyi a margók és a gombsor után marad."""
        if self._cover == (width, height):
            return
        self._cover = (width, height)
        self.setFixedWidth(width + 2 * PANEL_PAD)
        self._edit_base = max(28, height - self._chrome_height())
        self.card.setMinimumHeight(height)
        self._grow(relayout=False)
        self._fit()

    def _chrome_height(self) -> int:
        """A kártyából ennyit visz el minden, ami nem a szövegmező."""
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
        """A téma dönti el az elrendezést: gombsor, vagy irányított kártya (fejléc + egy lépés)."""
        g = theme.current()["guided"]
        self._guided = bool(g)
        self.head.setVisible(self._guided)
        self.bottom.setVisible(not self._guided)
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
        # a fejléc helye: a szöveg fölött, a Beszélő szellemnél alatta
        self.card_lay.removeWidget(self.head)
        self.card_lay.insertWidget(1 if g and g["head_below"] else 0, self.head)
        self.head_mark.setVisible(bool(g) and not g["speech"])
        speech = bool(g) and g["speech"]
        self.perch.setVisible(speech)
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
        # más a kártya kerete, más a szövegmező alapmagassága; a végleges méreteket az áthelyezett
        # elemek csak a következő körben adják, ezért akkor még egyszer mérünk
        self._remeasure_cover()
        QTimer.singleShot(0, self._remeasure_cover)

    def _remeasure_cover(self) -> None:
        if self._cover[0]:
            cover, self._cover = self._cover, (0, 0)
            self.cover(*cover)
            self.resized.emit()

    def _screen_h(self) -> int:
        scr = self.screen() or QApplication.primaryScreen()
        return scr.availableGeometry().height() if scr else 900

    def _grow(self, relayout: bool = True) -> None:
        """A szövegmező a beírt sorokkal nő (mint a Claude doboza), az előnézet a
        szöveg hosszával. A felső határ a képernyő hányada; efölött görget."""
        scr_h = self._screen_h()
        # szövegmező
        doc = self.edit.document()
        lines = max(1.0, doc.size().height())      # QPlainTextEdit: a (tördelt) sorok száma
        lines += self.edit.ghost_extra_lines()      # a prediktív folytatás is férjen el
        fm = self.edit.fontMetrics()
        want = int(lines * fm.lineSpacing() + 2 * doc.documentMargin()
                   + 2 * self.edit.frameWidth() + 6)
        edit_h = max(self._edit_base, min(want, int(scr_h * 0.45)))
        changed = False
        if self.edit.height() != edit_h or self.edit.minimumHeight() != edit_h:
            self.edit.setFixedHeight(edit_h)
            self.edit.ensureCursorVisible()      # a felső határnál a kurzor és a ghost maradjon látható
            changed = True
        # előnézet (diff)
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

    # -- fülek ----------------------------------------------------------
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
            self._set_status(t("saved_hint"))
            self.search.setFocus()
        else:
            self._set_status("")
            self.edit.setFocus()
        self._relayout()

    # -- billentyűk -----------------------------------------------------
    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit and event.type() == QEvent.KeyPress:
            key, mods = event.key(), event.modifiers()
            if key in (Qt.Key_Return, Qt.Key_Enter) and mods & Qt.ControlModifier:
                self._submit(send=True)
                return True
            if key == Qt.Key_Escape:
                self._submit(send=False)
                return True
            if key == Qt.Key_F5:
                self._manual_rerun()
                return True
            # skill-ajánló: saját gomb (a Tab a szövegjóslásé, a kék javaslaté és az irányított
            # kártyáé), ezért minden témában és minden más javaslat mellett is működik
            if key == Qt.Key_Space and self._rec and \
                    mods & ~Qt.KeypadModifier in (Qt.ControlModifier, Qt.ControlModifier | Qt.ShiftModifier):
                if mods & Qt.ShiftModifier:
                    self._reject_rec()
                else:
                    self._accept_rec()
                return True
            if self._guided and self._guided_key(key, mods):
                return True
            # az aktív (erősebben kiemelt) javaslat: Tab = elfogad, Shift+Tab = elvet.
            # Javaslat nélkül a Tab a szokásos módon működik.
            # prediktív szöveg: ha látszik ghost, a Tab azt fogadja el (a javaslat előtt)
            # Tab = a következő szó; két gyors Tab (DOUBLE_TAB_S-on belül) = a teljes javaslat
            if key == Qt.Key_Tab and not mods and self.edit.ghost() and self._ghost_visible():
                now = time.monotonic()
                double = now - self._last_tab < DOUBLE_TAB_S
                self._last_tab = 0.0 if double else now
                self._accept_ghost(whole=double)
                return True
            if key == Qt.Key_Right and mods & Qt.ControlModifier and self._ghost_visible():
                self._accept_ghost(whole=False)          # Ctrl+→: csak a következő szó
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
            self._flush_answers()     # a még mondattá nem alakult válasz se vesszen el
        text = (text if text is not None else self.edit.toPlainText()).strip()
        if not text:
            self.hide()
            return
        self.timer.stop()
        self.deep_timer.stop()        # elküldött szövegre már nem fizetünk drága kört
        self._set_status(t("sending") if send else t("handing"))
        self.edit.setEnabled(False)
        self._delivering = (text, send, from_saved)
        self._deliver(text, send)

    def on_delivered(self, ok: bool, message: str) -> None:
        self.edit.setEnabled(True)
        if ok:
            self._log_delivery()
            if not self._delivering or not self._delivering[2]:
                self._suppress = True
                self.edit.clear()
                self._suppress = False
                self._reset_suggestions()
            self._delivering = None
            self._show_tab(0)
            self.hide()
        else:
            self._delivering = None
            self._set_status(t("deliver_failed", msg=message))
            self.edit.setFocus()

    # -- napló ----------------------------------------------------------
    def _log(self, fn, *args) -> None:
        """A napló hibája (pl. zárolt fájl) soha nem akaszthatja meg a használatot."""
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
            for e in self._edits:      # függőben maradt javaslatok: a felhasználó nem döntött
                self._log(journal.add_edit, s, self._edits_level, e, "nem döntött")
            self._session = None
        s.update(self._session_meta(text))
        self._log(journal.finish, s, "send" if send else "paste", text, scores)
        self.vocab.add_text(text)          # a szókincs a saját promptjaidból tanul
        self.learner.refresh()             # az új elfogadások/elvetések azonnal számítanak
        if not from_saved:
            self._vault_log(s)
        if send:
            self.set_pending(s)

    def _vault_log(self, s: dict) -> None:
        """A lezárt munkamenet a vault napi Prompt-napló jegyzetébe (ha be van kapcsolva)."""
        if not self.cfg.get("vault_log", True):
            return
        try:
            promptlog.append_session(self.cfg["vault_path"], s, self._project, self._mode().title)
        except OSError as exc:
            print(f"vault-napló hiba: {exc}", flush=True)

    def flush_on_exit(self) -> None:
        """Kilépéskor (Kilépés menü, Ctrl+C, Windows kijelentkezés/leállítás) a panelben
        maradt, el nem küldött prompt is a naplóba és a vaultba kerül ("quit" jelöléssel).
        Egyszer fut le, akkor is, ha több kilépési jelzés érkezik."""
        if self._exit_flushed:
            return
        self._exit_flushed = True
        text = self.edit.toPlainText().strip()
        if not text:
            return
        s = self._ensure_session()
        self._log(journal.add_answers, s, self._answers)
        for e in self._edits:          # függőben maradt javaslatok: a felhasználó nem döntött
            self._log(journal.add_edit, s, self._edits_level, e, "nem döntött")
        s.update(self._session_meta(text))
        self._log(journal.finish, s, "quit", text, self._scores)
        self._vault_log(s)
        self._session = None

    def _vault_log_rewrite(self, s: dict, original: str, rewrite: dict) -> None:
        """Átíráskor azonnal a vaultba: az eredeti és a javított változat akkor is megmarad,
        ha a promptot soha nem küldöd el (a munkamenet-bejegyzés később kiegészíti)."""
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
        """Visszajelzés-kérés az előző elküldött promptra (a panel tetején)."""
        self._pending = s
        if s:
            first = " ".join(s.get("final_text", "").split())
            first = first[:70] + ("…" if len(first) > 70 else "")
            self.fb_label.setText(t("fb_question", first=first))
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
            self._refresh_modes()          # a módok az Obsidianban szerkeszthetők
            fade_in(self, 180)
            # A cover() a megjelenés előtt mér, amikor a Qt még nem rendezte el a soha nem
            # látott gyerekelemeket (elavult méret-gyorsítótár, pl. 359 px a helyes 229 helyett);
            # utána csak tartalomváltozás mérne újra. Ezért a show() után (még 0 átlátszósággal,
            # villanás nélkül) újramérünk; a resized jelzés az alsó élt is a helyére teszi.
            self._do_relayout()
        self.raise_()
        self.activateWindow()
        (self.search if self.page_saved.isVisible() else self.edit).setFocus()

    # -- pontozás -------------------------------------------------------
    def _render_scores(self, before: dict | None, after: dict | None = None) -> None:
        """Nagy pontszám és szempontonkénti sávok; ha van `after`, az előtte → utána változást is."""
        shown = after or before
        if not shown:
            self.score_view.clear()
            self._relayout()
            return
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
        """A pontszámmal együtt erősödik a kártya napfelkeltéje, fénye és a perem."""
        self.card.set_level(level)
        th = theme.current()
        alpha = int(th["glow_min"] + (th["glow_max"] - th["glow_min"]) * level)
        if abs(alpha - self._glow_alpha) >= 6:     # az árnyék újraszámolása drága, ritkítjuk
            self._glow_alpha = alpha
            self._card_glow.setColor(QColor(*th["glow"], alpha))
        self.level_changed.emit(level)

    def apply_theme(self, theme_id: object) -> None:
        """Téma váltása futás közben: a beállításokból élő előnézetként is hívódik."""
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
        """Sötét mód váltása futás közben; a beállításokból élő előnézetként is hívódik."""
        theme.set_dark(on)
        self.apply_theme(theme.current_id())

    # -- elemzés --------------------------------------------------------
    def _on_text(self) -> None:
        if self._suppress:
            return
        self._hide_preview()
        self._after = None
        self._seq += 1          # a futó elemzés/átírás eredménye elavult
        self.rewrite_btn.setEnabled(True)
        text = self.edit.toPlainText().strip()
        if text:
            self._ensure_session()
        elif self._session is not None:
            # kitörölte a szöveget: félbehagyott munkamenet (csak ha volt elemzés)
            if self._session["analyses"]:
                self._log(journal.add_answers, self._session, self._answers)
                self._session.update(self._session_meta(self._session["analyses"][0]["text"]))
                self._log(journal.finish, self._session, "abandon", "", None)
                self._vault_log(self._session)
            self._session = None
        self._update_lang(text)
        # a javaslatok közül csak az érvényesek maradnak: ha a kiemelt részbe belegépelt,
        # az a javaslat elvész; máshol gépelve a kiemelés a helyén marad (QTextCursor követi)
        self._edits = [e for e in self._edits if self._edit_valid(e)]
        self._render_fixes()
        if len(text) >= self.cfg["min_chars"]:
            self._render_scores(self._scores)   # a régi pontszám marad az újraelemzésig
            self.timer.start(self.cfg["pause_ms"])
            self.deep_timer.start(DEEP_PAUSE_MS)
        else:
            self.timer.stop()
            self.deep_timer.stop()
            self._reset_suggestions()

    def _run(self, fn, slot, new_seq: bool = True) -> None:
        """Háttérszálon futtat; a `seq` alapján az elavult eredményt eldobjuk.
        new_seq=False: ugyanahhoz a körhöz tartozó párhuzamos hívás (pl. pontszám + kérdések)."""
        if new_seq:
            self._seq += 1
        w = Worker(self._seq, fn)
        self._workers.add(w)
        w.done.connect(lambda seq, res, err, w=w: self._finish(w, seq, res, err, slot))
        w.start()

    def _finish(self, w: Worker, seq: int, res, err: str, slot) -> None:
        self._workers.discard(w)
        if seq == self._seq:
            slot(res, err)

    def _start_analysis(self) -> None:
        """A rövid gépelési szünet után csak pontoz (a Jev szinte ingyenes, ~1 mp). A kérdések és
        az automatikus javítás a drága kör (_maybe_deep), hosszabb szünet után."""
        self._refresh_rec()             # helyben, API nélkül (offline módban is)
        text, cfg = self.edit.toPlainText().strip(), dict(self.cfg)
        self._analyzed_text = text
        self._t0 = time.time()
        self._score_ms = None
        mode, path, language = self._mode_text(), cfg["vault_path"], self._lang
        self._seq += 1
        self._run(lambda: analyzer.score(text, cfg, mode, vault.load_bank(path), language),
                  self._scores_done, new_seq=False)

    def _maybe_deep(self, force: bool = False) -> None:
        """Drága kör (kérdések + javítás): csak érdemi változásnál (vagy kérésre), és egyszerre
        csak egy fut; ha futás közben változott a szöveg, a végén egyetlen pótló kör jön."""
        text = self.edit.toPlainText().strip()
        if len(text) < self.cfg["min_chars"]:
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
        """A drága kör eddigi ideje (a naplóba; a pontozás külön időzítővel indul)."""
        return int((time.time() - self._deep_t0) * 1000)

    def _manual_rerun(self) -> None:
        """↻ gomb / F5: azonnali újraelemzés, változástól függetlenül."""
        if len(self.edit.toPlainText().strip()) >= self.cfg["min_chars"]:
            self.timer.start(0)
            self._maybe_deep(force=True)

    def _run_deep(self, fn, slot) -> None:
        """Mint a _run, de a drága kör saját sorszámával: a közben gépelt pár betű nem dobja el
        a már kifizetett eredményt (a javaslatokat a _fix_done a mostani szövegben keresi meg)."""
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
        if not self._deep_busy and self._deep_pending:
            force, self._deep_pending, self._deep_force = self._deep_force, False, False
            self._maybe_deep(force)

    def _start_deep(self, text: str) -> None:
        """Két párhuzamos hívás: kérdések (~3-4 mp) és, ha be van kapcsolva, automatikus
        javítás. Mindegyik a saját eredményét jeleníti meg, amint megjön."""
        cfg = dict(self.cfg)
        self._deep_seq += 1
        self._deep_t0 = time.time()
        self._deep_text = self._deep_analyzed = text
        # a megválaszolt kérdések pillanatképe: a válasz `covered` sorszámai erre vonatkoznak
        answered = [{"id": q["id"], "question": q["question"], "answer": _answer_of(q) or MINDEGY}
                    for q in self._qs if _is_answered(q)]
        self._sent_answered = [a["question"] for a in answered]
        if self._guided:               # a kártya nem ugrál: a szám halványul, a sáv jelzi
            self._busy = True
            self.score_chip.set_busy(True)
            self._refresh_guide()
        else:
            self._set_status(t("analyzing"))
        project, mode, path = self._project, self._mode_text(), cfg["vault_path"]
        prefs = self.learner.preference_text()     # a naplóból tanult szokások a modellnek
        language = self._lang                      # egy körön belül mindkét hívás ugyanazt kapja
        self._run_deep(lambda: analyzer.questions(text, vault.load_bank(path), cfg, answered,
                                                  _with_prefs(vault.load_context(path, project), prefs),
                                                  mode, language),
                       self._questions_done)
        level = self.level_combo.currentData() or 0
        if level and cfg["mode"] == "api":
            self._run_deep(lambda: analyzer.autofix(text, level, cfg,
                                                    _with_prefs(vault.load_context(path, project), prefs),
                                                    mode, language),
                           lambda res, err: self._fix_done(res, err, level))

    def _update_lang(self, text: str) -> None:
        """A prompt nyelvének felismerése gépelés közben (olcsó heurisztika) + a jelző."""
        prev, self._lang = self._lang, lang.detect(text)
        short = lang.SHORT.get(self._lang, "")
        if prev is None or short != self.lang_label.text() or \
                self.lang_label.isHidden() == bool(short):
            self.lang_label.setText(short)
            self.lang_label.setToolTip(
                t("lang_tip", name=t("lang_" + self._lang)) if short else "")
            self.lang_label.setVisible(bool(short))

    def _session_meta(self, text: str) -> dict:
        """A naplóba kerülő környezet: mód, projekt, felület és a prompt nyelve."""
        return {"prompt_mode": self.cfg.get("prompt_mode", ""), "project": self._project,
                "target": self._target, "lang": lang.detect(text)}

    def set_target(self, target: str) -> None:
        """Melyik Claude-felület fölött vagyunk (desktop, claude.ai, Claude Code). Felület-profil:
        a felületen utoljára választott mód (Claude Code-ban alapból Kódolás); a projektkártya
        `pb_mod:` mezője ezt felülírja."""
        if not target or target == self._target:
            return
        old, self._target = self._target, target
        self.setToolTip(f"Prompt Buddy · {target}")
        if hasattr(self, "rec_line"):      # a régi felület ajánlása itt nem biztos, hogy indítható
            self._refresh_rec()
        # az elhagyott felület megjegyzi a módját (különben a Claude Code Kódolás módja
        # „átragadna” a desktop appra); a projektkártyából jövő mód nem a felületé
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
        """A mód szövege a modellnek, a felület megjegyzésével (pl. Claude Code: ágens)."""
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
        self._log(journal.add_answers, s, self._answers)   # az eddig adott válaszok
        scores = self._scores if self._score_ms is not None else {}
        self._log(journal.add_analysis, s, self._deep_analyzed, {**(scores or {}), **res},
                  self.cfg.get("prompt_mode", ""),
                  {"score": self._score_ms, "questions": self._deep_ms()})

        # A megválaszolt kérdés marad, KIVÉVE ha a prompt már maga tartalmazza a választ
        # (a felhasználó beleírta). A megválaszolatlanok helyére jönnek az újak.
        covered = {self._sent_answered[i] for i in res.get("covered", [])
                   if i < len(self._sent_answered)}
        keep = [q for q in self._qs if _is_answered(q) and q["question"] not in covered]
        gone = sum(1 for q in self._qs if _is_answered(q) and q["question"] in covered)
        kept = {q["question"] for q in keep}
        new = [{**q, "sel": [], "own": "", "mindegy": False}
               for q in res["questions"] if q["question"] not in kept
               and self.learner.allow_question(q.get("id", ""))]   # tanult: többnyire kihagyod
        self._qs = keep + new[:3]
        off = {f["question"] for f in self._filled if not f["on"]}
        self._filled = [{**f, "on": f["question"] not in off} for f in res.get("filled", [])]
        self._show_questions()

        self._new_q = len(new[:3])
        self._update_q_toggle()
        self._set_status(t("covered_gone", n=gone) if gone else "")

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
        self._rec, self._rec_skip, self._rec_done = None, set(), False   # új prompt: újra jöhet ajánlás
        self._render_rec()
        self.score_chip.set_busy(False)
        self._render_fixes()
        if not keep_scores:
            self._scores = self._after = None
            self.score_view.clear()
        self._show_questions()
        self._set_status("")

    # -- kérdések lenyitható sora -------------------------------------------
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

    # -- automatikus javítás: kék kiemelés + buborék -------------------------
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
            if not self.learner.allow_edit(e["category"]):   # tanult: ezt többnyire elveted
                hidden += 1
                continue
            if e["op"] == "append":
                if e["replace"] not in text:
                    appends.append(dict(e))
                continue
            # a szöveg az elemzés óta változhatott: a mostani szövegben keressük meg,
            # és egy dokumentumhoz kötött kurzorral jelöljük; a Qt ezt követi a további gépeléskor
            idx = text.find(e["find"])
            if idx < 0:
                continue
            cur = QTextCursor(doc)
            cur.setPosition(idx)
            cur.setPosition(idx + len(e["find"]), QTextCursor.KeepAnchor)
            spans.append({**e, "cur": cur})
        spans.sort(key=lambda e: e["cur"].selectionStart())
        self._edits = spans + appends          # szövegbeli sorrend, a hozzáfűzések a végén
        self._edits_level, self._active = level, 0
        if self._session is not None:
            self._session.setdefault("fix_runs", []).append(
                {"level": level, "n": len(edits), "hidden_by_learning": hidden,
                 "latency_ms": self._deep_ms()})
        self._render_fixes()

    def _edit_valid(self, e: dict) -> bool:
        """Még alkalmazható-e: a kiemelt rész szövege változatlan (nem gépelt bele),
        illetve a hozzáfűzendő mondat még nincs a szövegben."""
        text = self.edit.toPlainText()
        if e["op"] == "append":
            return e["replace"] not in text
        # A kurzor a közvetlenül utána gépelt szöveggel együtt nő: a kezdőponttól nézzük,
        # és ha a kiemelt rész ép, visszaszűkítjük az eredeti hosszra.
        cur, n = e["cur"], len(e["find"])
        start = cur.selectionStart()
        if text[start:start + n] != e["find"]:
            return False
        if cur.selectionEnd() != start + n:
            cur.setPosition(start)
            cur.setPosition(start + n, QTextCursor.KeepAnchor)
        return True

    def _render_fixes(self) -> None:
        """Kiemelés a szövegben (aktív: erősebb kék, a többi halvány) + buborék az aktív alatt."""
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
        self._place_tip()
        self._refresh_guide()
        if hasattr(self, "rec_line"):        # a kék javaslat elsőbbséget kap a Tabnál
            self._update_rec_active()

    def _place_tip(self) -> None:
        """A buborék az aktív kiemelés alá (ha nem fér, fölé); hozzáfűzésnél a szöveg végére."""
        if self._guided or not self._edits or not self.page_help.isVisible() or \
                not self.cfg.get("suggest_bubble", True):
            self.tip.hide()       # kikapcsolt buboréknál: kiemelés + súgó (egér fölé) marad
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
        # a gombsort ne takarja: ha a szövegmező alatt nem fér el, a kiemelés fölé kerül
        edit_bottom = self.edit.mapTo(self.card, self.edit.rect().bottomLeft()).y()
        if y + self.tip.height() > edit_bottom + 2:
            y = above.y() - self.tip.height() - 4
        self.tip.move(x, max(4, y))
        self.tip.show()
        self.tip.raise_()

    # -- irányított kártya: egyszerre egy lépés --------------------------------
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
        note = t("hint") if step == guide.IDLE and self.edit.toPlainText().strip() else ""
        fill = g["pill_bg"]
        if self._tab == 1 or not self.pv_row.isHidden():
            self.guide.clear()     # mentett promptok és átírás-előnézet: ott más a teendő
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
        # a kérdés és a válaszgombok a teljes szélességet kapják, a rövid gomb csak annyit, amennyi kell
        row = self.speech_row.layout()
        row.setStretch(0, 1 if q else 0)
        row.setStretch(1, 0 if q else 1)
        key = (step, note, q["question"] if q else "", self.guide.pill.text.text())
        if key != self._guide_key:
            self._guide_key = key
            self._relayout()

    def _guided_key(self, key: int, mods) -> bool:
        """Tab: az aktuális lépés elfogadása (ghostnál a következő szó, két gyors Tab az egész),
        Shift+Tab: elvetése, Alt+1…9: válasz a kérdésre."""
        if key == Qt.Key_Tab and not mods:
            if not self.edit.toPlainText().strip():
                return False
            now = time.monotonic()
            double = now - self._last_tab < DOUBLE_TAB_S
            self._last_tab = 0.0
            if self._current_step() == guide.GHOST:
                self._last_tab = 0.0 if double else now     # egy Tab: a következő szó, kettő: az egész
                self._accept_ghost(whole=double)
                self.cheer.emit()
            elif not double:                   # a dupla Tab másodikja ne fogadja el a következő lépést
                self._guide_accept(send=False)     # a küldés csak Ctrl+Enter vagy kattintás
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
            self._cseq += 1                    # a futó AI-folytatás se hozza vissza
            self._set_ghost("", self.edit.toPlainText())
        elif step == guide.FIX:
            self._reject_active()
        elif step == guide.QUESTION:
            q = self._current_question()
            q["mindegy"] = True                # a napló így tudja meg, hogy felesleges volt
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
        """A válasz rögtön megvan, a kártya továbblép; a mondat a háttérben készül, és a prompt
        végére kerül. Az új szöveg újra elemzést indít, ettől változik a pontszám."""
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
        if job not in self._answer_jobs:       # közben elküldte vagy kitörölte a promptot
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
        text = self.edit.toPlainText()
        cur = QTextCursor(self.edit.document())
        cur.movePosition(QTextCursor.End)
        cur.insertText(("" if not text or text[-1].isspace() else " ") + sentence)
        self._deep_requested = True    # az új tény újraelemzést kér, rövid mondatnál is
        self._render_guide()

    def _toggle_score(self) -> None:
        if not self._scores:
            QToolTip.showText(self.score_chip.mapToGlobal(self.score_chip.rect().bottomLeft()),
                              t("g_score_empty"), self.score_chip)
            return
        self._score_open = not self._score_open
        self.score_view.setVisible(self._score_open)
        self._relayout()

    def _build_more_menu(self) -> QMenu:
        """A gombsor helyett: minden ritkábban kell, mint a következő lépés."""
        menu = QMenu(self)
        rewrite = menu.addAction(t("rewrite"), self._start_rewrite)
        rewrite.setEnabled(self.rewrite_btn.isEnabled() and bool(self.edit.toPlainText().strip()))
        rewrite.setToolTip(t("rewrite_tip"))
        menu.addAction(t("save"), self._save_prompt)
        menu.addAction(t("g_back") if self._tab == 1 else t("g_saved"),
                       lambda: self._show_tab(0 if self._tab == 1 else 1))
        if self._project:
            menu.addAction(self.proj_btn.text(), self._open_project_card)
        levels = menu.addMenu(t("g_level"))
        for i in range(self.level_combo.count()):
            act = levels.addAction(self.level_combo.itemText(i))
            act.setCheckable(True)
            act.setChecked(i == self.level_combo.currentIndex())
            act.triggered.connect(lambda _c=False, n=i: self.level_combo.setCurrentIndex(n))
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

    # -- prediktív szöveg (ghost) -------------------------------------------
    def _ghost_visible(self) -> bool:
        cur = self.edit.textCursor()
        return bool(self.edit.ghost()) and cur.atEnd() and not cur.hasSelection()

    def _is_known(self, word: str) -> bool:
        """Kész szó-e a szókincs szerint (pl. "szkript"): ilyenkor a követett ghost elengedhető."""
        return self.vocab.count(word) > 0

    def _set_ghost(self, ghost: str, base: str, source: str = "local") -> None:
        """source: "local" (személyes n-gram) vagy "ai" – a naplóban ez alapján mérhető,
        melyik réteg spórol több gépelést."""
        self._ghost_base = base
        if ghost:
            self._ghost_source = source
        self.edit.set_ghost(ghost)

    def _complete_on_text(self) -> None:
        """Minden szövegváltozáskor: ha a gépelés a ghostot követi, az fogy; különben azonnal
        helyi szókiegészítés, és rövid szünet után AI-folytatás."""
        mode = self.cfg.get("complete_mode", "ai")
        text = self.edit.toPlainText()
        self.ctimer.stop()
        self._cseq += 1                        # a futó AI-kérés eredménye elavult
        if mode == "off" or self._suppress or not text.strip() or not self.edit.textCursor().atEnd():
            self._set_ghost("", text)
            return
        full = self._ghost_base + self.edit.ghost()
        following = (self.edit.ghost() and len(text) > len(self._ghost_base)
                     and text.startswith(self._ghost_base) and full.startswith(text))
        word = completer.current_word(text)
        rest = full[len(text):] if following else ""
        # a követett ghost elengedhető, ha a szó már kész, és a ghost ugyanazt a szót
        # nyújtaná tovább (pl. "szkript" + "ek"); a következő szóval folytatódó ghost marad
        word_done = bool(word and rest[:1].isalpha() and self._is_known(word)
                         and not self.vocab.complete(word))
        if following and not word_done:
            self._set_ghost(rest, text, self._ghost_source)
        else:
            # személyes n-gram: a szó befejezése a környezet alapján + biztos kifejezés-folytatás
            self._set_ghost(self.vocab.predict(text), text, "local")
        # AI csak akkor, ha nincs már követett, hosszabb ghost (költség) és van elég szöveg
        # mondatzáró írásjel (? ! .) után nem kérünk AI-t: ott a modell hajlamos a kérdésre
        # válaszolni a folytatás helyett (2026-10-13: "…adatokkal? ⟨Igen, de ellenőrizd…⟩")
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
        # csak ha közben nem gépelt tovább, és a kurzor még a végén van; hibát nem jelzünk
        if err or not res or seq != self._cseq or self.edit.toPlainText() != text:
            return
        if self.edit.textCursor().atEnd():
            self._set_ghost(res, text, "ai")

    def _accept_ghost(self, whole: bool) -> None:
        ghost = self.edit.ghost()
        part = ghost if whole else (re.match(r"\s*\S+", ghost) or re.match(r".*", ghost)).group(0)
        cur = self.edit.textCursor()
        cur.movePosition(QTextCursor.End)
        cur.insertText(part)                   # textChanged → a maradék ghost marad (követés)
        self.edit.setTextCursor(cur)
        if self._deep_text:                    # az elfogadott jóslás nem indít drága kört
            self._deep_text = (self._deep_text + part).strip()
        if self._session is not None:
            self._session.setdefault("completions", []).append(
                {"chars": len(part), "whole": whole, "source": self._ghost_source,
                 "t": time.strftime("%H:%M:%S")})

    def _edit_tooltip(self, pos: int) -> str:
        """Súgó a kiemelt javaslathoz (az egér alatti pozícióban), buborék nélküli módhoz."""
        for e in self._edits:
            if e["op"] == "replace" and e["cur"].selectionStart() <= pos <= e["cur"].selectionEnd():
                label = _category(e["category"])
                return f"{_change_text(e)}\n{label}: {e['reason']}\nTab ✓   Shift+Tab ✕"
        return ""

    def _cursor_moved(self) -> None:
        """Kattintás egy másik kiemelt részbe: az lesz az aktív javaslat."""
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

    # -- skill-/agent-/parancsajánló ------------------------------------------------------
    def _refresh_rec(self) -> None:
        """A rövid gépelési szünet után: a prompthoz illő telepített elem (helyben, ms alatt)."""
        text = self.edit.toPlainText().strip()
        rec = None
        # elfogadás után ennél a promptnál nincs több ajánlás (a claude.ai-on a kérő mondat
        # szavai különben újabb, láncolt ajánlást váltanának ki)
        if self.cfg.get("recommend_tools", True) and text and not self._rec_done:
            surface = recommender.surface_of(self._target)
            if surface:
                try:
                    cands = recommender.candidates(tools_catalog.cached(),
                                                   vault.load_tool_notes(self.cfg["vault_path"]))
                    rec = recommender.recommend(text, cands, surface, self._rec_skip)
                except Exception:        # noqa: BLE001 – kiegészítő funkció: a pontozást nem állíthatja le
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
        """Kiemelve, amíg van ajánlás (a Ctrl+Space mindig azt fogadja el)."""
        active = bool(self._rec)
        if self.rec_line.property("active") is not active:
            self.rec_line.setProperty("active", active)
            self.rec_line.style().unpolish(self.rec_line)
            self.rec_line.style().polish(self.rec_line)

    def _accept_rec(self) -> None:
        """Beillesztés a prompt elejére (Ctrl+Z visszavonja); nem számít érdemi változásnak."""
        rec, self._rec = self._rec, None
        if rec is None:
            return
        self._rec_skip.add(rec.id)
        self._rec_done = True
        prefix = recommender.insert_text("", rec, rec.surface, self._lang or "")
        cur = QTextCursor(self.edit.document())
        cur.movePosition(QTextCursor.Start)
        cur.insertText(prefix)
        if self._deep_text:       # a saját változtatásunk nem indít drága kört
            self._deep_text = prefix + self._deep_text
        self._render_rec()

    def _reject_rec(self) -> None:
        if self._rec:
            self._rec_skip.add(self._rec.id)
        self._rec = None
        self._render_rec()

    def _accept_edit(self, e: dict) -> None:
        """A tárolt kurzorral cserél, így a Ctrl+Z visszavonja, és pontosan a kiemelt
        példány cserélődik akkor is, ha ugyanaz a szöveg többször szerepel."""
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
        if self._deep_text:       # a saját változtatásunk nem számít érdemi változásnak
            self._deep_text = (analyzer.apply_edit(self._deep_text, e) or self._deep_text).strip()
        self._log(journal.add_edit, self._ensure_session(), self._edits_level, e, "elfogadva")
        self._render_fixes()
        self.cheer.emit()
        self.edit.setFocus()

    def _reject_edit(self, e: dict) -> None:
        if e in self._edits:
            self._edits.remove(e)
        s = self._ensure_session()
        s.setdefault("rejected_fix", []).append([e["find"], e["replace"]])
        self._log(journal.add_edit, s, self._edits_level, e, "elvetve")
        self._render_fixes()
        self.edit.setFocus()

    # -- módok és javítási szint ---------------------------------------------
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
        """auto=True: a program választott (projektkártya, felület), nem a felhasználó;
        ilyenkor nem jegyezzük meg a felület módjaként."""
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
            if self._target:            # felület-profil: a kézi választás erre a felületre megmarad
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
            self._seq += 1          # a régi beállítással futó hívások eredménye elavult
            self._deep_seq += 1
            self.timer.start(200)
            self._deep_requested = True      # egy időzítő: több gyors váltás is egyetlen kört indít
            self.deep_timer.start(200)

    @property
    def _answers(self) -> dict[str, str]:
        """Kérdés → válasz (a naplónak és az átírásnak); a kontextusból kitöltöttekkel együtt."""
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
        if self._guided:              # egyesével, a lépés-sávban jönnek (_render_guide)
            self.questions.hide()
            self.q_toggle.hide()
            self._refresh_guide()
            return
        while self.q_lay.count():
            item = self.q_lay.takeAt(0)
            if item.widget():
                item.widget().hide()          # a deleteLater csak a következő körben töröl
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
        # csak lenyitva látszanak; csukva a sor mutatja a darabszámot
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
            self._update_q_toggle()        # a sor a megválaszoltak számát is mutatja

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

    # -- újraírás -------------------------------------------------------
    def _start_rewrite(self) -> None:
        text = self.edit.toPlainText().strip()
        if not text:
            return
        cfg, answers = dict(self.cfg), dict(self._answers)
        self._log(journal.add_answers, self._ensure_session(), answers)
        answers = {q: a for q, a in answers.items() if a != MINDEGY}
        self.timer.stop()
        self.deep_timer.stop()        # az átírás alatt nem jönnek új kérdések és javaslatok
        self.rewrite_btn.setEnabled(False)
        self._set_status(t("rewriting"))
        project, mode, prefs = self._project, self._mode_text(), self.learner.preference_text()
        language = lang.detect(text)           # az átírás a felhasználó eredeti nyelvén készül
        self._run(lambda: analyzer.rewrite_and_score(
            text, answers, vault.load_bank(cfg["vault_path"]), cfg,
            _with_prefs(vault.load_context(cfg["vault_path"], project), prefs), mode, language),
            self._rewrite_done)

    # -- projekt-kontextus -------------------------------------------------
    def set_project(self, project: str) -> None:
        """Az aktív Claude projekt (a tracker olvassa a fejlécből). A gomb mutatja,
        van-e már kártyája a vaultban."""
        if project == self._project and self.proj_btn.isHidden() != bool(project):
            return
        self._project = project
        if project:
            try:
                has_card = vault.project_card(self.cfg["vault_path"], project).exists()
            except OSError:
                has_card = False
            self.proj_btn.setText(f"📁 {project}" + ("" if has_card else " +"))
            self.proj_btn.setToolTip(t("proj_open_tip") if has_card else t("proj_new_tip"))
            # a projektkártya `pb_mod:` mezője a projekt alapértelmezett módja
            if (pm := modes.project_mode(self.cfg["vault_path"], project)) and \
                    pm != self.cfg.get("prompt_mode") and self.mode_combo.findData(pm) >= 0:
                self._select_mode(pm, auto=True)
                self._mode_src = "project"
                self._set_status(t("mode_by_project", mode=self._mode_title()))
        # a Mentett fülön a szülő (help_actions) rejti el, itt csak a saját állapota számít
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
        rewrite = {
            "text": res["text"], "answers": dict(self._answers),
            "score_after": res["after"]["score"] if res["after"] else None,
            "scores_after": res["after"]["scores"] if res["after"] else None,
            "truncated": bool(res.get("truncated")),   # a válasz a hosszkorláton állt meg
            "accepted": None}    # None = nem döntött (továbbírt / elküldte így)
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
        self._hide_preview()

    def _use_improved(self) -> None:
        self._mark_rewrite(True)
        after = self._after
        self._suppress = True
        self.edit.setPlainText(self._improved)
        self._suppress = False
        self._hide_preview()
        self._scores = after             # a bekerült szöveg pontszáma az új alap
        self._reset_suggestions(keep_scores=True)
        self._render_scores(self._scores)
        self._set_status(t("improved_in"))
        self.edit.setFocus()

    def _hide_preview(self) -> None:
        if self.preview.isVisible():
            self.preview.hide()
            self.pv_row.hide()
            self._after = None
            self._render_scores(self._scores)   # vissza az előtte-állapotra (relayoutol)
            self._render_guide()

    # -- mentett promptok -----------------------------------------------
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
            return
        self._ensure_session()["saved"] = True
        self._set_status(t("saved_as", name=path.name))
        self.saved_prompt.emit(path)

    def _reload_saved(self) -> None:
        """A kézzel mentett promptok (vault) és a korábbi promptok (helyi napló: elküldött,
        beillesztett, átírt…) egy listában; a kézi mentés nem feltétel."""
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
            # ajánlás: csak az aktuális prompthoz kapcsolódók, relevancia szerint; üres vagy
            # nagyon rövid promptnál (None) mind; a kereső továbbra is mindegyik közt keres
            ranked = relevance.rank(self.edit.toPlainText(), [f"{s.title}\n{s.body}" for s in items])
            if ranked is not None:
                ranked = ranked[:SUGGEST_MAX]          # csak a leghasznosabbak (azonos pontnál az újabb)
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
            info.setFlags(Qt.NoItemFlags)     # tájékoztató sor: nem választható, nem tölt be
            self.saved_list.addItem(info)
        if self.saved_list.count() == 0:
            self.saved_list.addItem(QListWidgetItem(
                t("no_match") if needle else t("no_saved")))

    def _load_saved(self, item: QListWidgetItem) -> None:
        body = item.data(Qt.UserRole)
        if not body:
            return
        self._show_tab(0)
        self.edit.setPlainText(body)    # elemzést is indít
        self.edit.setFocus()

    def _paste_saved(self, item: QListWidgetItem) -> None:
        body = item.data(Qt.UserRole)
        if body:
            self._submit(send=False, text=body, from_saved=True)

    def _open_settings(self) -> None:
        self._settings = SettingsDialog(self.cfg, self.apply_theme, self.apply_dark)
        self._settings.exec()
        if not self.cfg.get("fix_spelling", True):     # a már kiemelt helyesírási javaslatok is el
            self._edits = [e for e in self._edits if e["category"] != "helyesiras"]
            self._render_fixes()
        if theme.current_id() != theme.resolve(self.cfg.get("panel_theme")) or \
                theme.is_dark() != bool(self.cfg.get("dark_mode", False)):
            theme.set_dark(self.cfg.get("dark_mode", False))
            self.apply_theme(self.cfg.get("panel_theme"))   # bezárta mentés nélkül: vissza az előzőre
        if self.cfg.get("ui_lang", "en") != i18n.current():
            i18n.set_language(self.cfg["ui_lang"])
            self.retranslate()
            self.language_changed.emit()
        self._place_tip()                  # a buborék be/ki kapcsolása azonnal érvényes
        self.activateWindow()


class Controller:
    def __init__(self, tracker: ClaudeTracker, cfg: dict) -> None:
        self.tracker, self.cfg = tracker, cfg
        self.panel = InputPanel(tracker.deliver, cfg)
        self.bubble = Bubble(self.toggle_panel)
        self.glow = EdgeGlow()
        self.toast = Toast()
        self.panel_wanted = False
        self.state = State()
        self.watcher = WindowWatcher(self.apply, self._move_end)
        # átméretezés közben a becsült pozíció után rövid csend múlva újramérünk
        self.settle = QTimer(singleShot=True)
        self.settle.timeout.connect(tracker.remeasure)
        tracker.changed.connect(self.on_state)
        tracker.delivered.connect(self.on_delivered)
        self.panel.resized.connect(self.apply)
        self.panel.saved_prompt.connect(self._saved)
        self.panel.feedback_pending.connect(self.bubble.set_pending)
        self.panel.language_changed.connect(lambda: self.bubble.set_pending(self.bubble._pending))
        self.panel.level_changed.connect(self.glow.set_level)
        self.panel.cheer.connect(self.bubble.hop)
        self.panel.theme_changed.connect(self._theme_changed)
        try:
            self.panel.set_pending(journal.pending_feedback())
        except OSError:
            pass

    def _theme_changed(self) -> None:
        self.bubble.update()
        self.glow.update()
        self.toast.apply_theme()

    def toggle_panel(self) -> None:
        self.panel_wanted = not self.panel_wanted
        self.apply()
        if self.panel_wanted:
            self.panel.open()

    def on_delivered(self, ok: bool, message: str) -> None:
        self.panel.on_delivered(ok, message)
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
        self.panel.hide()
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
            # Claude háttérben / tálcán: elrejtünk mindent, a beírt szöveg megmarad
            self._hide_all()
            return
        left, top, right, bottom = inp
        lx, ly = to_logical(left, top)
        rx, by = to_logical(right, bottom)
        # gömb: a doboz jobb oldalán, függőlegesen középen (a gömb fénye ~8 px)
        self.bubble.move(int(rx) + GAP - 8, int((ly + by) / 2 - ORB / 2))
        if not self.bubble.isVisible():
            fade_in(self.bubble)
        if self.cfg.get("edge_glow", True):
            # a látható keret köré (a GetWindowRect a láthatatlan szegélyt is tartalmazza)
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
        if self.panel_wanted:
            # a kártya bal/jobb/alsó éle = a Claude doboz élei; tartalom esetén felfelé nő
            self.panel.cover(int(rx - lx), int(by - ly))
            self.panel.move(int(lx) - PANEL_PAD, int(by) + PANEL_PAD - self.panel.height())
            if not self.panel.isVisible():
                self.panel.open()
        else:
            self.panel.hide()


def make_tray(app: QApplication, controller: Controller) -> QSystemTrayIcon:
    """Tálcaikon: így mindig van mód a beállításokra és a kilépésre."""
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
    tray._menu = menu   # a menü élettartamát a tray-hez kötjük
    tray.show()
    return tray


def start_tool_keywords(cfg: dict) -> None:
    """C) automatikus kulcsszavak a jegyzetből hiányzó skillekhez: háttérszálon, ha be van kapcsolva."""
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
    # Csak eszközablakaink vannak (buborék, panel); enélkül a Beállítások ablak
    # bezárásakor a Qt "utolsó ablak bezárult"-nak venné, és kilépne.
    app.setQuitOnLastWindowClosed(False)
    # egyszerre csak egy példány fusson (pl. dupla kattintás az asztali ikonon)
    config.CFG_DIR.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(config.CFG_DIR / "app.lock"))
    lock.setStaleLockTime(0)          # összeomlás utáni árva zárat a Qt PID alapján felismeri
    if not lock.tryLock(100):
        print(t("already_running"), flush=True)
        return 0
    # az SDK importja és a kliens felépítése ~1-2 mp: előre, háttérben, nem az első elemzéskor
    threading.Thread(target=analyzer.warm_up, daemon=True).start()

    def last_week() -> None:        # az előző hét összefoglalója, ha még nincs meg
        try:
            weekly.ensure_last_week(cfg["vault_path"])
        except OSError:
            pass
    threading.Thread(target=last_week, daemon=True).start()
    start_tool_keywords(cfg)
    tracker = ClaudeTracker(os.getpid())
    controller = Controller(tracker, cfg)  # noqa: F841 – életben kell tartani
    tray = make_tray(app, controller)      # noqa: F841 – életben kell tartani
    if "--debug" in sys.argv:
        tracker.changed.connect(lambda s: print(s, flush=True))
        tracker.delivered.connect(lambda ok, m: print("deliver:", ok, m, flush=True))
    tracker.start()
    # kilépéskor a panelben maradt, el nem küldött prompt is mentődik; a Windows
    # kijelentkezés/leállítás a commitDataRequest jelzéssel érkezik (a kilépés előtt)
    app.aboutToQuit.connect(controller.panel.flush_on_exit)
    app.commitDataRequest.connect(lambda _manager: controller.panel.flush_on_exit())
    app.aboutToQuit.connect(tracker.stop)
    # Ctrl+C a terminálban: a Qt eseményhurka alatt a Python csak akkor kezeli a jelzést,
    # ha időnként visszakapja a vezérlést, ezért egy üres időzítő "felébreszti"
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(300)
    app.aboutToQuit.connect(controller.watcher.unwatch)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
