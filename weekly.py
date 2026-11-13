"""Heti összefoglaló a vaultba: `50 Prompt Buddy/Heti összefoglaló/ÉÉÉÉ-Www.md`.

A helyi naplóból számol: mennyit javultak a promptok, mi volt hasznos (elfogadott javaslatok,
megválaszolt kérdések), mit vetettél el, mennyit spórolt a prediktív szöveg, milyen gyors volt.
Szöveget (promptokat) nem másol, csak számokat, így céges tartalom nem kerül bele.
"""

from __future__ import annotations

import datetime as dt
import statistics
from collections import Counter
from pathlib import Path

import analyzer
import journal
import lang
import vault
from learner import Learner

DIR = "Heti összefoglaló"


def _week_bounds(day: dt.date) -> tuple[dt.date, dt.date]:
    start = day - dt.timedelta(days=day.weekday())
    return start, start + dt.timedelta(days=7)


def _in_week(t: str, start: dt.date, end: dt.date) -> bool:
    try:
        d = dt.date.fromisoformat(t[:10])
    except (TypeError, ValueError):
        return False
    return start <= d < end


def week_path(vault_path: str, day: dt.date) -> Path:
    y, w, _ = day.isocalendar()
    return vault.ensure(vault_path) / vault.layout(vault_path).weekly / f"{y}-W{w:02d}.md"


def write(vault_path: str, day: dt.date | None = None) -> Path:
    """Az adott nap hetének összefoglalója (felülírja, ha már létezik)."""
    day = day or dt.date.today()
    start, end = _week_bounds(day)
    rows = journal.read_all()
    sessions = [r for r in rows if r.get("type") == "session"
                and _in_week(r.get("ended") or r.get("started", ""), start, end)]
    done = [s for s in sessions if s.get("action") in ("send", "paste")]
    fb = Counter(r["rating"] for r in rows
                 if r.get("type") == "feedback" and _in_week(r.get("t", ""), start, end))
    gains = [s["final_score"] - s["analyses"][0]["score"] for s in done
             if s.get("final_score") is not None and s.get("analyses")
             and s["analyses"][0].get("score") is not None]
    edits = Counter((e["category"], e["status"]) for s in sessions for e in s.get("edits", []))
    cats = sorted({c for c, _ in edits})
    rewrites = [w for s in sessions for w in s.get("rewrites", [])]
    comp = [c for s in sessions for c in s.get("completions", [])]
    lat_q = [a["latency_ms"]["questions"] for s in sessions for a in s.get("analyses", [])
             if (a.get("latency_ms") or {}).get("questions")]
    lat_s = [a["latency_ms"]["score"] for s in sessions for a in s.get("analyses", [])
             if (a.get("latency_ms") or {}).get("score")]
    modes = Counter(s.get("prompt_mode") or "általános" for s in done)
    langs = Counter(lang.NAMES.get(s.get("lang", ""), "ismeretlen") for s in done)
    targets = Counter(s.get("target") or "Claude desktop" for s in done)
    by_source = Counter()
    for c in comp:
        by_source[c.get("source", "local")] += c["chars"]

    y, w, _ = start.isocalendar()
    lines = [
        "---", "tags: [prompt-buddy, heti-osszefoglalo]",
        f"created: {dt.date.today().isoformat()}", *vault.author_line().splitlines(),
        f"aliases: [Prompt Buddy {y}-W{w:02d}]", "tipus: export", "---",
        f"# Prompt Buddy – heti összefoglaló, {y}. {w}. hét",
        f"*{start.isoformat()} – {(end - dt.timedelta(days=1)).isoformat()} · automatikusan a helyi naplóból; "
        "promptszöveget nem tartalmaz.*", "",
        "## Röviden",
        f"- Promptok: **{len(done)}** elküldve/beillesztve, {len(sessions) - len(done)} félbehagyva",
        f"- Pontszám-javulás (első elemzés → elküldött): "
        + (f"**{statistics.mean(gains):+.1f}** átlag, medián {statistics.median(gains):+.0f}" if gains else "nincs adat"),
        f"- Átírás: {len(rewrites)}×, ebből {sum(1 for r in rewrites if r.get('accepted') is True)} elfogadva",
        f"- Visszajelzés a válaszokra: " + (", ".join(f"{journal.RATINGS.get(k, k)} {v}" for k, v in fb.items())
                                            or "nem adtál"),
        f"- Prediktív szöveg: {len(comp)} elfogadás, ~{sum(c['chars'] for c in comp)} karakter, amit nem kellett begépelni"
        + (f" (helyi: {by_source['local']}, AI: {by_source['ai']})" if comp else ""),
        "- Nyelvek: " + (", ".join(f"{k} {v}" for k, v in langs.most_common()) or "—"),
        "- Felületek: " + (", ".join(f"{k} {v}" for k, v in targets.most_common()) or "—"),
        f"- Válaszidő (medián): pontszám {statistics.median(lat_s) / 1000:.1f} mp, kérdések {statistics.median(lat_q) / 1000:.1f} mp"
        if lat_s and lat_q else "- Válaszidő: nincs adat",
        "- Módok: " + (", ".join(f"{m} {n}" for m, n in modes.most_common()) or "—"), "",
        "## Javaslatok a héten",
        "| Kategória | Elfogadva | Elvetve | Nem döntött |", "|---|---|---|---|",
    ]
    for c in cats:
        lines.append(f"| {analyzer.CATEGORY_LABELS.get(c, c)} | {edits[(c, 'elfogadva')]} | "
                     f"{edits[(c, 'elvetve')]} | {edits[(c, 'nem döntött')]} |")
    if not cats:
        lines.append("| — | | | |")
    learner = Learner()
    learner.refresh()
    lines += ["", "## Mit tanult eddig (az összes napló alapján, 30 napos felezéssel)",
              "| Fajta | Név | Elfogadva | Elvetve | Elfogadási esély |", "|---|---|---|---|---|"]
    for kind, name, a, r, m in learner.summary_rows():
        mark = " ⬇ ritkábban mutatja" if a + r >= 3 and m < 0.35 else ""
        lines.append(f"| {kind} | {name} | {a:.1f} | {r:.1f} | {m:.0%}{mark} |")
    lines += ["", "> [!info] Hogyan használja",
              "> Amit rendszeresen elvetsz vagy kihagysz, azt ritkábban mutatja, de néha még felajánlja,"
              " hogy észrevegye, ha megváltozik a szokásod. Részletek: [[Prompt Buddy]]."]
    path = week_path(vault_path, start)
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def ensure_last_week(vault_path: str) -> Path | None:
    """Indításkor: az előző hét összefoglalója, ha még nincs meg (és volt használat)."""
    last = dt.date.today() - dt.timedelta(days=7)
    path = week_path(vault_path, last)
    if path.exists():
        return None
    start, end = _week_bounds(last)
    if not any(r.get("type") == "session" and _in_week(r.get("started", ""), start, end)
               for r in journal.read_all()):
        return None
    return write(vault_path, last)
