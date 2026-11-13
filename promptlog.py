"""Prompt-napló a vaultban: minden munkamenet (eredeti, javított, elküldött prompt + mérések)
napi jegyzetbe: `50 Prompt Buddy/Prompt-napló/ÉÉÉÉ-HH-NN.md`.

Ez a tudásbázis bővítésére szolgál (kereshető, Obsidianból linkelhető). A teljes, gépi
napló továbbra is a helyi JSONL (journal.py). A `#privát` jelölésű prompt nem kerül a vaultba.
"""

from __future__ import annotations

import time
from pathlib import Path

import analyzer
import lang
import vault

LOG_DIR = "Prompt-napló"
PRIVATE_MARKERS = ("#private", "#privát", "#privat", "pb:private")
ACTIONS = {"send": "elküldve", "paste": "beillesztve", "abandon": "félbehagyva",
           "quit": "kilépéskor mentve (nem küldve)"}


def is_private(*texts: str) -> bool:
    low = " ".join(t or "" for t in texts).lower()
    return any(m in low for m in PRIVATE_MARKERS)


def _day_file(vault_path: str) -> Path:
    base = vault.ensure(vault_path) / vault.layout(vault_path).log
    base.mkdir(exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    path = base / f"{day}.md"
    if not path.exists():
        path.write_text(
            "---\ntags: [prompt-buddy, prompt-naplo]\n"
            f"created: {day}\n{vault.author_line()}aliases: [Prompt-napló {day}]\n"
            "tipus: export\n---\n"
            f"# Prompt-napló — {day}\n\n"
            "> [!info] Automatikus napló\n"
            "> A Prompt Buddy írja: munkamenetenként az eredeti, a javított és az elküldött prompt,\n"
            "> a pontszámok és a visszajelzés. `#privát` jelölésű prompt nem kerül ide.\n"
            "> Ki/bekapcsolás: ⚙ Beállítások → Prompt-napló a vaultba.\n", encoding="utf-8")
    return path


def _quote(text: str) -> str:
    return "\n".join("> " + ln if ln.strip() else ">" for ln in text.strip().splitlines())


def _scores_line(first: dict | None, final: dict | None) -> str:
    if not first and not final:
        return "nincs mérés"
    a, b = first or {}, final or {}
    head = (f"{a.get('score')} → {b.get('score')}" if a and b and a.get("score") != b.get("score")
            else str((b or a).get("score")))
    dims = []
    for d, label in analyzer.DIMS.items():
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
    final_scores = ({"score": s["final_score"], "scores": s.get("final_scores") or {}}
                    if s.get("final_score") is not None else None)
    qs = {q["q"] for a in s.get("analyses", []) for q in a["questions"]}
    answered = [a for a in s.get("answers", []) if a.get("id") != "kontextus"]
    mindegy = sum(1 for a in answered if a["a"] == "(mindegy)")
    edits = s.get("edits", [])
    rewrites = s.get("rewrites", [])
    head = " · ".join(x for x in (time.strftime("%H:%M"), mode_title, s.get("target", ""), project,
                                  lang.SHORT.get(s.get("lang", ""), ""),
                                  ACTIONS.get(s.get("action", ""), s.get("action", ""))) if x)
    lines = [f"\n## {head}",
             f"- Azonosító: `{s['id']}`",
             f"- Pontszám: {_scores_line(first, final_scores)}",
             f"- Kérdések: {len(qs)} feltéve, {len(answered) - mindegy} megválaszolva"
             + (f", {mindegy} „mindegy”" if mindegy else ""),
             f"- Automatikus javítások: {sum(1 for e in edits if e['status'] == 'elfogadva')} "
             f"elfogadva, {sum(1 for e in edits if e['status'] == 'elvetve')} elvetve",
             ]
    if rewrites:
        acc = {True: "elfogadva", False: "elvetve", None: "nem döntött"}[rewrites[-1].get("accepted")]
        lines.append(f"- Átírás: {len(rewrites)}×, az utolsó {acc}"
                     + (f", pontszám utána: {rewrites[-1].get('score_after')}"
                        if rewrites[-1].get("score_after") is not None else ""))
    if answered:
        lines.append("- Válaszok: " + "; ".join(f"{a['q']} → {a['a']}" for a in answered[:6]))
    lines += ["", "**Eredeti prompt**", _quote(original)]
    final = s.get("final_text", "")
    if final.strip() and final.strip() != original.strip():
        lines += ["", "**Elküldött / végső prompt**", _quote(final)]
    if rewrites and rewrites[-1].get("accepted") is not True:
        if rewrites[-1].get("vault_logged"):
            lines += ["", "*A javasolt átírás már átíráskor mentve (lásd az „Átírás” bejegyzést "
                      "ugyanezzel az azonosítóval).*"]
        else:
            lines += ["", "**Javasolt átírás (nem használt)**", _quote(rewrites[-1]["text"])]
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
    after = ({"score": rewrite["score_after"], "scores": rewrite.get("scores_after") or {}}
             if rewrite.get("score_after") is not None else None)
    head = " · ".join(x for x in (time.strftime("%H:%M"), "Átírás", mode_title,
                                  meta.get("target", ""), meta.get("project", ""),
                                  lang.SHORT.get(meta.get("lang", ""), "")) if x)
    answers = [f"{q} → {a}" for q, a in (rewrite.get("answers") or {}).items()
               if a and a != "(mindegy)"]
    lines = [f"\n## {head}",
             f"- Azonosító: `{session_id}`",
             f"- Pontszám: {_scores_line(before, after)}"]
    if answers:
        lines.append("- Válaszok: " + "; ".join(answers[:6]))
    lines += ["", "**Eredeti prompt**", _quote(original),
              "", "**Javított változat**", _quote(rewrite["text"])]
    with path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def append_feedback(vault_path: str, session_id: str, rating_label: str) -> None:
    path = _day_file(vault_path)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"\n- {time.strftime('%H:%M')} visszajelzés a `{session_id}` munkamenetre: "
                f"{rating_label}\n")
