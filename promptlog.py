"""Prompt-napló a vaultban: minden munkamenet (eredeti, javított, elküldött prompt + mérések)
napi jegyzetbe: `50 Prompt Buddy/Prompt-napló/ÉÉÉÉ-HH-NN.md` (angol vaultban
`Prompt Buddy/Prompt log/`). A szöveg a vault nyelvén készül (vault.layout), nem a felületén.

Ez a tudásbázis bővítésére szolgál (kereshető, Obsidianból linkelhető). A teljes, gépi
napló továbbra is a helyi JSONL (journal.py). A `#privát` jelölésű prompt nem kerül a vaultba.
"""

from __future__ import annotations

import time
from pathlib import Path

import analyzer
import journal
import lang
import vault

LOG_DIR = "Prompt-napló"
PRIVATE_MARKERS = ("#private", "#privát", "#privat", "pb:private")
ACTIONS = {"send": "elküldve", "paste": "beillesztve", "abandon": "félbehagyva",
           "quit": "kilépéskor mentve (nem küldve)"}
ACTIONS_EN = {"send": "sent", "paste": "pasted", "abandon": "abandoned", "quit": "saved on quit (not sent)"}

# a jegyzet szövegei nyelvenként (a magyar a korábbi, változatlan szöveg)
_T = {
    "hu": {
        "front": "---\ntags: [prompt-buddy, prompt-naplo]\ncreated: {day}\n{author}aliases: [Prompt-napló {day}]\n"
                 "tipus: export\n---\n",
        "title": "# Prompt-napló — {day}\n\n",
        "info": "> [!info] Automatikus napló\n"
                "> A Prompt Buddy írja: munkamenetenként az eredeti, a javított és az elküldött prompt,\n"
                "> a pontszámok és a visszajelzés. `#privát` jelölésű prompt nem kerül ide.\n"
                "> Ki/bekapcsolás: ⚙ Beállítások → Prompt-napló a vaultba.\n",
        "no_score": "nincs mérés", "id": "Azonosító", "score": "Pontszám",
        "questions": "- Kérdések: {asked} feltéve, {answered} megválaszolva",
        "whatever": ", {n} „mindegy”",
        "fixes": "- Automatikus javítások: {acc} elfogadva, {rej} elvetve",
        "accepted": "elfogadva", "rejected": "elvetve", "undecided": "nem döntött",
        "rewrite": "- Átírás: {n}×, az utolsó {state}", "score_after": ", pontszám utána: {s}",
        "answers": "- Válaszok: ", "original": "**Eredeti prompt**", "final": "**Elküldött / végső prompt**",
        "logged": "*A javasolt átírás már átíráskor mentve (lásd az „Átírás” bejegyzést "
                  "ugyanezzel az azonosítóval).*",
        "unused": "**Javasolt átírás (nem használt)**", "rewrite_head": "Átírás",
        "improved": "**Javított változat**", "feedback": "visszajelzés a `{sid}` munkamenetre",
    },
    "en": {
        "front": "---\ntags: [prompt-buddy, prompt-log]\ncreated: {day}\n{author}aliases: [Prompt log {day}]\n"
                 "type: log\n---\n",
        "title": "# Prompt log — {day}\n\n",
        "info": "> [!info] Automatic log\n"
                "> Written by Prompt Buddy: for every session the original, the improved and the sent prompt,\n"
                "> the scores and the feedback. Prompts tagged `#private` are never written here.\n"
                "> Turn on/off: ⚙ Settings → Prompt log to the vault.\n",
        "no_score": "not measured", "id": "Id", "score": "Score",
        "questions": "- Questions: {asked} asked, {answered} answered",
        "whatever": ", {n} \"doesn't matter\"",
        "fixes": "- Automatic fixes: {acc} accepted, {rej} rejected",
        "accepted": "accepted", "rejected": "rejected", "undecided": "undecided",
        "rewrite": "- Rewrite: {n}×, the last one {state}", "score_after": ", score after: {s}",
        "answers": "- Answers: ", "original": "**Original prompt**", "final": "**Sent / final prompt**",
        "logged": "*The suggested rewrite was saved when it was made (see the \"Rewrite\" entry "
                  "with the same id).*",
        "unused": "**Suggested rewrite (not used)**", "rewrite_head": "Rewrite",
        "improved": "**Improved version**", "feedback": "feedback on session `{sid}`",
    },
}


def is_private(*texts: str) -> bool:
    low = " ".join(t or "" for t in texts).lower()
    return any(m in low for m in PRIVATE_MARKERS)


def _lang(vault_path: str) -> str:
    return vault.layout(vault_path).lang


def _day_file(vault_path: str) -> Path:
    base = vault.ensure(vault_path) / vault.layout(vault_path).log
    base.mkdir(exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    path = base / f"{day}.md"
    if not path.exists():
        t = _T[_lang(vault_path)]
        path.write_text(t["front"].format(day=day, author=vault.author_line(_lang(vault_path)))
                        + t["title"].format(day=day) + t["info"], encoding="utf-8")
    return path


def _quote(text: str) -> str:
    return "\n".join("> " + ln if ln.strip() else ">" for ln in text.strip().splitlines())


def _scores_line(first: dict | None, final: dict | None, language: str = "hu") -> str:
    if not first and not final:
        return _T[language]["no_score"]
    a, b = first or {}, final or {}
    head = (f"{a.get('score')} → {b.get('score')}" if a and b and a.get("score") != b.get("score")
            else str((b or a).get("score")))
    dims = []
    for d, label in (analyzer.DIMS_EN if language == "en" else analyzer.DIMS).items():
        x, y = (a.get("scores") or {}).get(d), (b.get("scores") or {}).get(d)
        if x is None and y is None:
            continue
        dims.append(f"{label} {x}→{y}" if x is not None and y is not None and x != y
                    else f"{label} {y if y is not None else x}")
    return f"**{head}**" + (f" ({', '.join(dims)})" if dims else "")


def append_session(vault_path: str, s: dict, project: str, mode_title: str) -> Path | None:
    """Egy lezárt munkamenet hozzáfűzése a napi jegyzethez. None, ha privát vagy üres."""
    first = s["analyses"][0] if s.get("analyses") else None
    original = (first or {}).get("text", "") or s.get("final_text", "")
    if not original.strip() or is_private(original, s.get("final_text", "")):
        return None
    path = _day_file(vault_path)
    language = _lang(vault_path)
    t = _T[language]
    final_scores = ({"score": s["final_score"], "scores": s.get("final_scores") or {}}
                    if s.get("final_score") is not None else None)
    qs = {q["q"] for a in s.get("analyses", []) for q in a["questions"]}
    answered = [a for a in s.get("answers", []) if a.get("id") != "kontextus"]
    mindegy = sum(1 for a in answered if a["a"] == "(mindegy)")
    edits = s.get("edits", [])
    rewrites = s.get("rewrites", [])
    actions = ACTIONS_EN if language == "en" else ACTIONS
    head = " · ".join(x for x in (time.strftime("%H:%M"), mode_title, s.get("target", ""), project,
                                  lang.SHORT.get(s.get("lang", ""), ""),
                                  actions.get(s.get("action", ""), s.get("action", ""))) if x)
    lines = [f"\n## {head}",
             f"- {t['id']}: `{s['id']}`",
             f"- {t['score']}: {_scores_line(first, final_scores, language)}",
             t["questions"].format(asked=len(qs), answered=len(answered) - mindegy)
             + (t["whatever"].format(n=mindegy) if mindegy else ""),
             t["fixes"].format(acc=sum(1 for e in edits if e["status"] == "elfogadva"),
                               rej=sum(1 for e in edits if e["status"] == "elvetve")),
             ]
    if rewrites:
        state = {True: t["accepted"], False: t["rejected"], None: t["undecided"]}[rewrites[-1].get("accepted")]
        lines.append(t["rewrite"].format(n=len(rewrites), state=state)
                     + (t["score_after"].format(s=rewrites[-1].get("score_after"))
                        if rewrites[-1].get("score_after") is not None else ""))
    if answered:
        lines.append(t["answers"] + "; ".join(f"{a['q']} → {a['a']}" for a in answered[:6]))
    lines += ["", t["original"], _quote(original)]
    final = s.get("final_text", "")
    if final.strip() and final.strip() != original.strip():
        lines += ["", t["final"], _quote(final)]
    if rewrites and rewrites[-1].get("accepted") is not True:
        if rewrites[-1].get("vault_logged"):
            lines += ["", t["logged"]]
        else:
            lines += ["", t["unused"], _quote(rewrites[-1]["text"])]
    with path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def append_rewrite(vault_path: str, session_id: str, original: str, rewrite: dict,
                   before: dict | None, meta: dict, mode_title: str) -> Path | None:
    """Átíráskor azonnal: az eredeti és a javított változat, akkor is, ha a prompt soha nem
    kerül elküldésre. A munkamenet későbbi bejegyzése ugyanezzel az azonosítóval egészíti ki.
    None, ha privát vagy üres."""
    if not original.strip() or not rewrite.get("text", "").strip() \
            or is_private(original, rewrite["text"]):
        return None
    path = _day_file(vault_path)
    language = _lang(vault_path)
    t = _T[language]
    after = ({"score": rewrite["score_after"], "scores": rewrite.get("scores_after") or {}}
             if rewrite.get("score_after") is not None else None)
    head = " · ".join(x for x in (time.strftime("%H:%M"), t["rewrite_head"], mode_title,
                                  meta.get("target", ""), meta.get("project", ""),
                                  lang.SHORT.get(meta.get("lang", ""), "")) if x)
    answers = [f"{q} → {a}" for q, a in (rewrite.get("answers") or {}).items()
               if a and a != "(mindegy)"]
    lines = [f"\n## {head}",
             f"- {t['id']}: `{session_id}`",
             f"- {t['score']}: {_scores_line(before, after, language)}"]
    if answers:
        lines.append(t["answers"] + "; ".join(answers[:6]))
    lines += ["", t["original"], _quote(original),
              "", t["improved"], _quote(rewrite["text"])]
    with path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def append_feedback(vault_path: str, session_id: str, rating: str) -> None:
    """`rating`: a journal.RATINGS kulcsa; a címke a vault nyelvén kerül a jegyzetbe."""
    path = _day_file(vault_path)
    label = journal.rating_label(rating, _lang(vault_path))
    with path.open("a", encoding="utf-8") as f:
        f.write(f"\n- {time.strftime('%H:%M')} {_T[_lang(vault_path)]['feedback'].format(sid=session_id)}: "
                f"{label}\n")
