"""Earlier prompts for the Saved tab: every sent, pasted, saved-on-quit or abandoned prompt
and every rewrite, without manual saving.

The source is the local log (journal.py), not the vault's prompt log notes: same content, but
machine-readable (parsing the markdown entries would be fragile). Prompts tagged `#private`
do not appear here either, just as they never go to the vault. The log is never modified.
"""

from __future__ import annotations

import time
from pathlib import Path

import journal
import promptlog
from i18n import t
from saved import Saved

MAX_ENTRIES = 500        # at most this many earlier prompts (keeps the relevance ranking in milliseconds)


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _stamp(t_iso: str) -> str:
    """"2026-10-16T13:49:47" → "2026-10-16 13:49"."""
    return t_iso[:16].replace("T", " ") if t_iso else ""


def entries() -> list[tuple[str, Saved]]:
    """(timestamp, item) pairs, newest first. Empty list on read errors (the Saved tab still
    works with the manual saves)."""
    try:
        rows = journal.read_all()
    except (OSError, ValueError):          # ValueError: e.g. a log file with broken encoding
        return []
    out: list[tuple[str, Saved]] = []
    for s in rows:
        if s.get("type") != "session":
            continue
        when = s.get("ended") or s.get("started") or ""
        action = s.get("action", "")
        final = (s.get("final_text") or "").strip()
        if not final and action == "abandon" and s.get("analyses"):
            final = (s["analyses"][-1].get("text") or "").strip()   # abandoned: the last analysed text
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
    """Manually saved and earlier prompts in one list, newest first. Identical texts appear
    only once (the manual save, if there is one)."""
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
    stamped.sort(key=lambda x: x[0], reverse=True)       # stable: at equal times the manual one comes first
    return [s for _when, s in stamped]
