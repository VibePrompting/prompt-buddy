"""Weekly summary in the vault: `<root>/<weekly>/YYYY-Www.md` (see vault.Layout).

Computed from the local log: how much the prompts improved, what was useful (accepted
suggestions, answered questions), what you rejected, how much the predictive text saved, how
fast it was. Copies no text (prompts), only numbers, so no company content ends up in it.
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
    """The summary of the given day's week (overwrites it if it exists)."""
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
    en = vault.layout(vault_path).lang == "en"
    t = _T["en" if en else "hu"]
    modes = Counter(s.get("prompt_mode") or t["general"] for s in done)
    names = lang.NAMES_EN if en else lang.NAMES
    langs = Counter(names.get(s.get("lang", ""), t["unknown"]) for s in done)
    targets = Counter(s.get("target") or "Claude desktop" for s in done)
    by_source = Counter()
    for c in comp:
        by_source[c.get("source", "local")] += c["chars"]
    ratings = journal.RATINGS_EN if en else journal.RATINGS
    labels = analyzer.CATEGORY_LABELS_EN if en else analyzer.CATEGORY_LABELS

    y, w, _ = start.isocalendar()
    lines = [
        "---", f"tags: [prompt-buddy, {t['tag']}]",
        f"created: {dt.date.today().isoformat()}", *vault.author_line("en" if en else "hu").splitlines(),
        f"aliases: [Prompt Buddy {y}-W{w:02d}]", t["type"], "---",
        t["title"].format(y=y, w=w),
        t["sub"].format(a=start.isoformat(), b=(end - dt.timedelta(days=1)).isoformat()), "",
        t["short"],
        t["prompts"].format(done=len(done), left=len(sessions) - len(done)),
        t["gain"] + (t["gain_v"].format(mean=statistics.mean(gains), med=statistics.median(gains))
                     if gains else t["no_data"]),
        t["rewrites"].format(n=len(rewrites), acc=sum(1 for r in rewrites if r.get("accepted") is True)),
        t["feedback"] + (", ".join(f"{ratings.get(k, k)} {v}" for k, v in fb.items()) or t["no_fb"]),
        t["completion"].format(n=len(comp), chars=sum(c["chars"] for c in comp))
        + (t["completion_src"].format(local=by_source["local"], ai=by_source["ai"]) if comp else ""),
        t["langs"] + (", ".join(f"{k} {v}" for k, v in langs.most_common()) or "—"),
        t["targets"] + (", ".join(f"{k} {v}" for k, v in targets.most_common()) or "—"),
        t["latency"].format(s=statistics.median(lat_s) / 1000, q=statistics.median(lat_q) / 1000)
        if lat_s and lat_q else t["latency_none"],
        t["modes"] + (", ".join(f"{m} {n}" for m, n in modes.most_common()) or "—"), "",
        t["week_fixes"],
        t["fix_head"], "|---|---|---|---|",
    ]
    for c in cats:
        lines.append(f"| {labels.get(c, c)} | {edits[(c, 'elfogadva')]} | "
                     f"{edits[(c, 'elvetve')]} | {edits[(c, 'nem döntött')]} |")
    if not cats:
        lines.append("| — | | | |")
    learner = Learner()
    learner.refresh()
    lines += ["", t["learned"], t["learned_head"], "|---|---|---|---|---|"]
    for kind, name, a, r, m in learner.summary_rows("en" if en else "hu"):
        mark = t["less"] if a + r >= 3 and m < 0.35 else ""
        lines.append(f"| {kind} | {name} | {a:.1f} | {r:.1f} | {m:.0%}{mark} |")
    lines += ["", t["how"], t["how1"] + t["how2"]]
    path = week_path(vault_path, start)
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def ensure_last_week(vault_path: str) -> Path | None:
    """At startup: last week's summary, if it does not exist yet (and there was usage)."""
    last = dt.date.today() - dt.timedelta(days=7)
    path = week_path(vault_path, last)
    if path.exists():
        return None
    start, end = _week_bounds(last)
    if not any(r.get("type") == "session" and _in_week(r.get("started", ""), start, end)
               for r in journal.read_all()):
        return None
    return write(vault_path, last)


# the note's texts per language (the Hungarian one is the earlier, unchanged text)
_T = {
    "hu": {
        "general": "általános", "unknown": "ismeretlen", "tag": "heti-osszefoglalo", "type": "tipus: export",
        "title": "# Prompt Buddy – heti összefoglaló, {y}. {w}. hét",
        "sub": "*{a} – {b} · automatikusan a helyi naplóból; promptszöveget nem tartalmaz.*",
        "short": "## Röviden",
        "prompts": "- Promptok: **{done}** elküldve/beillesztve, {left} félbehagyva",
        "gain": "- Pontszám-javulás (első elemzés → elküldött): ",
        "gain_v": "**{mean:+.1f}** átlag, medián {med:+.0f}", "no_data": "nincs adat",
        "rewrites": "- Átírás: {n}×, ebből {acc} elfogadva",
        "feedback": "- Visszajelzés a válaszokra: ", "no_fb": "nem adtál",
        "completion": "- Prediktív szöveg: {n} elfogadás, ~{chars} karakter, amit nem kellett begépelni",
        "completion_src": " (helyi: {local}, AI: {ai})",
        "langs": "- Nyelvek: ", "targets": "- Felületek: ",
        "latency": "- Válaszidő (medián): pontszám {s:.1f} mp, kérdések {q:.1f} mp",
        "latency_none": "- Válaszidő: nincs adat", "modes": "- Módok: ",
        "week_fixes": "## Javaslatok a héten",
        "fix_head": "| Kategória | Elfogadva | Elvetve | Nem döntött |",
        "learned": "## Mit tanult eddig (az összes napló alapján, 30 napos felezéssel)",
        "learned_head": "| Fajta | Név | Elfogadva | Elvetve | Elfogadási esély |",
        "less": " ⬇ ritkábban mutatja",
        "how": "> [!info] Hogyan használja",
        "how1": "> Amit rendszeresen elvetsz vagy kihagysz, azt ritkábban mutatja, de néha még felajánlja,",
        "how2": " hogy észrevegye, ha megváltozik a szokásod. Részletek: [[Prompt Buddy]].",
    },
    "en": {
        "general": "general", "unknown": "unknown", "tag": "weekly-summary", "type": "type: log",
        "title": "# Prompt Buddy – weekly summary, {y} week {w}",
        "sub": "*{a} – {b} · generated from the local log; contains no prompt text.*",
        "short": "## In short",
        "prompts": "- Prompts: **{done}** sent/pasted, {left} abandoned",
        "gain": "- Score gain (first analysis → sent): ",
        "gain_v": "**{mean:+.1f}** mean, median {med:+.0f}", "no_data": "no data",
        "rewrites": "- Rewrites: {n}×, {acc} of them accepted",
        "feedback": "- Feedback on the answers: ", "no_fb": "none given",
        "completion": "- Predictive text: {n} accepted, ~{chars} characters you did not have to type",
        "completion_src": " (local: {local}, AI: {ai})",
        "langs": "- Languages: ", "targets": "- Surfaces: ",
        "latency": "- Response time (median): score {s:.1f} s, questions {q:.1f} s",
        "latency_none": "- Response time: no data", "modes": "- Modes: ",
        "week_fixes": "## Suggestions this week",
        "fix_head": "| Category | Accepted | Rejected | Undecided |",
        "learned": "## What it has learned so far (from the whole log, 30-day half-life)",
        "learned_head": "| Kind | Name | Accepted | Rejected | Chance of acceptance |",
        "less": " ⬇ shown less often",
        "how": "> [!info] How it uses this",
        "how1": "> What you regularly reject or skip is shown less often, but still offered now and then,",
        "how2": " so it notices if your habits change.",
    },
}
