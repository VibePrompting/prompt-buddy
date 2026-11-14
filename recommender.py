"""Skill, agent and command suggestions: which installed item fits the prompt being written.

Local, no API, under a millisecond (runs in the short typing pause). Matching builds on the
stemming of relevance.py and the bilingual keywords of the vault's skill note:
  - a keyword (also multi-word) matches when all its stems are in the prompt; two stems
    match if equal, or (from 4 letters) one is the start of the other – so Hungarian inflected
    forms match too („ötletem” ~ „ötlet”, „funkciót” ~ „funkció”);
  - the score is the number of distinct prompt stems covered (related keywords do not count
    twice), plus the description's words at a quarter point each (at most 1);
  - a suggestion needs at least REC_MIN_SCORE points and at least one keyword hit; on a tie
    the order in the note decides.
"""

from __future__ import annotations

from dataclasses import dataclass

import i18n
import relevance
from tools_catalog import Tool
from vault import ToolNote

REC_MIN_SCORE = 2.0
DESC_WEIGHT, DESC_MAX = 0.25, 1.0
MIN_PREFIX = 4           # for stems shorter than this only an exact match counts
MIN_QUERY_TERMS = 2      # no suggestion below this many content words
_VOWELS = "aáeéiíoóöőuúüű"


@dataclass(frozen=True)
class Candidate:
    id: str
    kind: str
    name: str
    surfaces: frozenset[str]
    when_hu: str
    when_en: str
    description: str
    keywords: tuple[frozenset[str], ...]   # stems per keyword (no empty keyword, unique)
    desc_terms: frozenset[str]


@dataclass(frozen=True)
class Recommendation:
    id: str
    kind: str
    name: str
    label: str           # what the line shows: "/superpowers:brainstorming", "Explore agent", "docx skill"
    surface: str
    when_hu: str
    when_en: str
    description: str


def surface_of(target: str) -> str:
    """From the tracker's target name: "claude-code" | "claude-ai" | "" (no suggestions)."""
    if target.startswith("Claude Code"):
        return "claude-code"
    if target in ("Claude desktop", "claude.ai"):
        return "claude-ai"
    return ""


def candidates(tools: list[Tool], notes: dict[str, ToolNote]) -> list[Candidate]:
    """The discovered items (with or without a note) and the built-in note items, in the note's
    order, then those without a note. A note item that is neither discovered nor built in is left out."""
    by_id = {t.id: t for t in tools}
    order = [i for i, n in notes.items() if i in by_id or n.builtin] + [t.id for t in tools if t.id not in notes]
    out: list[Candidate] = []
    for i in order:
        tool, note = by_id.get(i), notes.get(i)
        kws: list[frozenset[str]] = []
        for kw in (note.keywords if note else []):
            stems = frozenset(relevance.terms(kw))
            if stems and stems not in kws:
                kws.append(stems)
        out.append(Candidate(
            id=i, kind=(tool.kind if tool else note.kind),
            name=(tool.name if tool else i.split(":")[-1]),
            surfaces=(tool.surfaces if tool else note.surfaces),
            when_hu=note.when_hu if note else "", when_en=note.when_en if note else "",
            description=tool.description if tool else "",
            keywords=tuple(kws), desc_terms=frozenset(relevance.terms(tool.description if tool else ""))))
    return out


def _match(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= MIN_PREFIX and (a.startswith(b) or b.startswith(a)))


def _covered(stems: frozenset[str], query: set[str]) -> set[str]:
    """The prompt stems a keyword covers; empty if any stem of the keyword is missing."""
    hit: set[str] = set()
    for s in stems:
        found = {q for q in query if _match(s, q)}
        if not found:
            return set()
        hit |= found
    return hit


def _score(c: Candidate, query: set[str]) -> float:
    covered: set[str] = set()
    for stems in c.keywords:
        covered |= _covered(stems, query)
    if not covered:
        return 0.0
    extra = {q for q in query - covered if any(_match(d, q) for d in c.desc_terms)}
    return len(covered) + min(DESC_MAX, DESC_WEIGHT * len(extra))


def recommend(prompt: str, cands: list[Candidate], surface: str, skip: set[str]) -> Recommendation | None:
    if not surface or prompt.lstrip().startswith("/"):
        return None
    query = set(relevance.terms(prompt))
    if len(query) < MIN_QUERY_TERMS:
        return None
    best, best_score = None, 0.0
    for c in cands:
        if surface not in c.surfaces or c.id in skip:
            continue
        s = _score(c, query)
        if s >= REC_MIN_SCORE and s > best_score:
            best, best_score = c, s
    if best is None:
        return None
    if surface == "claude-code":
        label = f"{best.id} agent" if best.kind == "agent" else f"/{best.id}"
    else:
        label = f"{best.name} skill"
    return Recommendation(best.id, best.kind, best.name, label, surface,
                          best.when_hu, best.when_en, best.description)


def why(rec: Recommendation) -> str:
    """A one-line reason in the interface language; if there is none, the description's first sentence."""
    text = rec.when_en if i18n.current() == "en" else rec.when_hu
    text = text or rec.when_hu or rec.when_en
    return text or rec.description.split(". ")[0].strip()


def insert_text(prompt: str, rec: Recommendation, surface: str, language: str) -> str:
    """The prompt with the suggestion: in Claude Code a skill/command → "/id " at the start;
    for an agent and on claude.ai a request sentence at the start, in the prompt's language (English when unsure)."""
    if surface == "claude-code" and rec.kind != "agent":
        return f"/{rec.id} {prompt}"
    name = rec.id if surface == "claude-code" else rec.name
    what = "agent" if rec.kind == "agent" else "skill"
    if language == "hu":
        article = "az" if name[:1].lower() in _VOWELS else "a"
        sentence = f"Használd {article} {name} {what}et." if what == "agent" else f"Használd {article} {name} skillt."
    else:
        sentence = f"Use the {name} {what}."
    return f"{sentence} {prompt}"
