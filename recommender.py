"""Skill-, agent- és parancsajánló: melyik telepített elem illik a készülő prompthoz.

Helyben, API nélkül, ms alatt (a gépelés közbeni rövid szünetben fut). Az egyezés a
relevance.py tövesítésére épül, a vault `Skill-ajánló.md` kétnyelvű kulcsszavaival:
  - egy kulcsszó (több szavas is) akkor talál, ha minden töve megvan a promptban; két tő
    egyezik, ha azonos, vagy (legalább 4 betűnél) az egyik a másik eleje – így a magyar ragos
    alak is talál („ötletem” ~ „ötlet”, „funkciót” ~ „funkció”);
  - a pontszám a lefedett, különböző prompt-tövek száma (a rokon kulcsszavak nem duplázódnak),
    plusz a leírás szavai negyed ponttal (legfeljebb 1);
  - ajánlás csak legalább REC_MIN_SCORE ponttól és legalább egy kulcsszó-találattal; holtversenynél
    a jegyzetbeli sorrend dönt.
"""

from __future__ import annotations

from dataclasses import dataclass

import i18n
import relevance
from tools_catalog import Tool
from vault import ToolNote

REC_MIN_SCORE = 2.0
DESC_WEIGHT, DESC_MAX = 0.25, 1.0
MIN_PREFIX = 4           # ennél rövidebb tőnél csak a pontos egyezés számít
MIN_QUERY_TERMS = 2      # ennél kevesebb tartalmi szónál nincs ajánlás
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
    keywords: tuple[frozenset[str], ...]   # kulcsszavanként a tövek (üres kulcsszó nélkül, egyedi)
    desc_terms: frozenset[str]


@dataclass(frozen=True)
class Recommendation:
    id: str
    kind: str
    name: str
    label: str           # amit a sor mutat: "/superpowers:brainstorming", "Explore agent", "docx skill"
    surface: str
    when_hu: str
    when_en: str
    description: str


def surface_of(target: str) -> str:
    """A tracker célfelület-nevéből: "claude-code" | "claude-ai" | "" (nem ajánlunk)."""
    if target.startswith("Claude Code"):
        return "claude-code"
    if target in ("Claude desktop", "claude.ai"):
        return "claude-ai"
    return ""


def candidates(tools: list[Tool], notes: dict[str, ToolNote]) -> list[Candidate]:
    """A felfedezett elemek (jegyzettel vagy anélkül) és a beépített jegyzet-elemek; a jegyzet
    sorrendjében, utána a jegyzet nélküliek. Felfedezetlen, nem beépített jegyzet kimarad."""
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
    """A kulcsszó által lefedett prompt-tövek; üres, ha a kulcsszó valamelyik töve hiányzik."""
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
    """Egy soros magyarázat a felület nyelvén; ha nincs, a leírás első mondata."""
    text = rec.when_en if i18n.current() == "en" else rec.when_hu
    text = text or rec.when_hu or rec.when_en
    return text or rec.description.split(". ")[0].strip()


def insert_text(prompt: str, rec: Recommendation, surface: str, language: str) -> str:
    """A prompt az ajánlással: Claude Code-ban skill/parancs → "/azonosító " az elejére;
    agentnél és a claude.ai-on kérő mondat az elejére, a prompt nyelvén (bizonytalanul angolul)."""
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
