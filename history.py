"""Korábbi promptok a Mentett fülhöz: minden elküldött, beillesztett, kilépéskor mentett vagy
félbehagyott prompt és minden átírás, kézi mentés nélkül.

Forrás a helyi napló (journal.py), nem a vault Prompt-napló jegyzetei: ugyanazt tartalmazza,
de gépileg olvasható formában (a markdown-bejegyzések értelmezése törékeny volna). A `#privát`
jelölésű prompt itt sem jelenik meg, ahogy a vaultba sem kerül. A naplót nem módosítja.
"""

from __future__ import annotations

import time
from pathlib import Path

import journal
import promptlog
from i18n import t
from saved import Saved

MAX_ENTRIES = 500        # a legutóbbi ennyi korábbi prompt (a relevancia-számítás így ms-os marad)


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _stamp(t_iso: str) -> str:
    """"2026-10-16T13:49:47" → "2026-10-16 13:49"."""
    return t_iso[:16].replace("T", " ") if t_iso else ""


def entries() -> list[tuple[str, Saved]]:
    """(időbélyeg, tétel) párok, a legújabb elöl. Olvasási hibánál üres lista (a Mentett fül
    a kézi mentésekkel akkor is működik)."""
    try:
        rows = journal.read_all()
    except (OSError, ValueError):          # ValueError: pl. sérült kódolású naplófájl
        return []
    out: list[tuple[str, Saved]] = []
    for s in rows:
        if s.get("type") != "session":
            continue
        when = s.get("ended") or s.get("started") or ""
        action = s.get("action", "")
        final = (s.get("final_text") or "").strip()
        if not final and action == "abandon" and s.get("analyses"):
            final = (s["analyses"][-1].get("text") or "").strip()   # félbehagyott: az utolsó elemzett szöveg
        texts = []
        if final:
            texts.append((final, t("hist_" + action) if action in ("send", "paste", "quit", "abandon")
                          else action))
        for w in s.get("rewrites", []):
            if (w.get("text") or "").strip():
                texts.append((w["text"].strip(), t("hist_rewrite")))
        for text, kind in texts:
            if promptlog.is_private(text):
                continue
            out.append((when, Saved(path=Path(), title=f"{_stamp(when)} · {kind}",
                                    date=when[:10], body=text)))
    out.sort(key=lambda x: x[0], reverse=True)
    return out[:MAX_ENTRIES]


def merged(manual: list[Saved]) -> list[Saved]:
    """A kézzel mentett és a korábbi promptok egy listában, a legújabb elöl. Azonos szövegből
    csak egy marad (a kézi mentés, ha az is van)."""
    stamped: list[tuple[str, Saved]] = []
    for s in manual:
        try:
            mtime = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(s.path.stat().st_mtime))
        except OSError:
            mtime = s.date
        stamped.append((mtime, s))
    seen = {_norm(s.body) for s in manual}
    for when, s in entries():
        key = _norm(s.body)
        if key not in seen:
            seen.add(key)
            stamped.append((when, s))
    stamped.sort(key=lambda x: x[0], reverse=True)       # stabil: azonos időnél a kézi elöl
    return [s for _when, s in stamped]
