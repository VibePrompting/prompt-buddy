"""Obsidian vault handling: writes only into Prompt Buddy's own folder, never touches the rest of the vault.

The folder is `50 Prompt Buddy/` (Hungarian layout, a numbered project folder by the original
user's vault convention) or `Prompt Buddy/` (English layout); see Layout.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import config
import templates_en
from tools_default import DEFAULT_TOOLS_NOTE, default_tools_note

CONTEXT_MAX_CHARS = 8000   # this much context goes to the analyser (cost / latency)


@dataclass(frozen=True)
class Layout:
    """Language and names (folders, notes) of the vault's Prompt Buddy folder."""
    lang: str
    root: str
    context: str
    projects: str
    modes: str
    saved: str
    log: str
    weekly: str
    bank: str
    tools: str
    about_me: str
    about_pb: str


HU = Layout("hu", "50 Prompt Buddy", "Kontextus", "Projektek", "Módok", "Mentett promptok",
            "Prompt-napló", "Heti összefoglaló", "Kérdésbank.md", "Skill-ajánló.md", "Rólam.md",
            "A Prompt Buddyról.md")
EN = Layout("en", "Prompt Buddy", "Context", "Projects", "Modes", "Saved prompts", "Prompt log",
            "Weekly summary", "Question bank.md", "Skill suggestions.md", "About me.md",
            "About Prompt Buddy.md")
# old names (the Hungarian layout), only for existing imports
FOLDER, TOOLS_NOTE, CONTEXT_DIR = HU.root, HU.tools, HU.context

_layouts: dict[str, Layout] = {}


def layout(vault_path: str) -> Layout:
    """Which layout the vault uses: the existing folder decides (Hungarian first, only folders
    count); if neither exists, the interface language. Only an answer found on disk is cached:
    if the folder appears later (e.g. sync not finished yet), it is noticed."""
    key = str(vault_path)
    if key in _layouts:
        return _layouts[key]
    base = Path(vault_path)
    if (base / HU.root).is_dir():
        found = HU
    elif (base / EN.root).is_dir():
        found = EN
    else:
        return HU if config.load().get("ui_lang") == "hu" else EN
    _layouts[key] = found
    return found


def clear_layout_cache() -> None:
    _layouts.clear()


def ui_names(vault_path: str) -> dict[str, str]:
    """The vault folders and notes named in the UI, in the vault's own language (for i18n formatting)."""
    lay = layout(vault_path)
    return {"log": lay.log, "saved": lay.saved, "tools": lay.tools.removesuffix(".md")}

DEFAULT_ABOUT_ME = """\
---
tags: [prompt-buddy, kontextus]
created: {date}
{felelos}aliases: [Rólam]
tipus: hatter
---
# Rólam

<!-- Kontextuskártya: amit a Prompt Buddy (és Claude) rólad tudjon, hogy ne kérdezze meg újra.
A szakaszokat töltsd ki röviden; az üresen hagyottakat az app kihagyja.
Ide NE kerüljön titok, jelszó, kereskedelmi adat (lásd Vault-konvenciók). -->

## Szerep és munkakör

## Cég, csapat, kinek dolgozom

## Eszközök és rendszerek, amiket használok

## Állandó preferenciák
<!-- pl. nyelv: magyar; tömör válaszok; felsorolás a folyó szöveg helyett -->

## Gyakori feladattípusok
"""

DEFAULT_PROJECT_CARD = """\
---
tags: [prompt-buddy, kontextus]
created: {date}
{felelos}aliases: []
tipus: hatter
pb_mod:   # a projekt alapértelmezett Prompt Buddy-módja, pl. kodolas, iskola, uzleti, elemzes, dokumentacio, marketing
---
# {name}

<!-- Projektkártya: amit Claude ebben a Claude-projektben már tud (projekt-utasítások,
csatolt fájlok, fontos döntések). A Prompt Buddy ezekre nem kérdez rá, és a javításnál
felhasználja. Röviden; az üres szakaszokat az app kihagyja. Titok, kereskedelmi adat ne kerüljön ide. -->

## Miről szól a projekt

## Amit Claude a projektben már tud (utasítások, csatolt fájlok)

## Szokásos kimenet (formátum, nyelv, közönség)

## Kapcsolódó jegyzet
<!-- pl. [[Projekt MOC]] -->
"""

DEFAULT_ABOUT_PB = """\
---
tags: [prompt-buddy, kontextus]
created: {date}
{felelos}aliases: []
tipus: hatter
---
# A Prompt Buddyról

A Prompt Buddy az a prompt-segéd, amelyben a felhasználó éppen gépel: a Claude beviteli
doboza fölött fut, pontozza a promptot, tisztázó kérdéseket tesz fel és javításokat javasol.
Nem része a felhasználó feladatának: ne kérdezz rá, mi a Prompt Buddy vagy mire való.
"""

DEFAULT_BANK = """\
---
tags: [prompt-buddy, kerdesbank]
created: {date}
{felelos}aliases: [Prompt Buddy Kérdésbank]
tipus: hatter
---
# Kérdésbank

Minden `##` szakasz egy kérdés-tétel. A mezők: `kérdés`, `mikor` (mikor érdemes feltenni),
`opciók` (pontosvesszővel), `kulcsszavak` (offline módban: ha a promptban egyik sincs, hiányzik).
Szabadon szerkesztheted, az app minden elemzésnél újraolvassa.

## cel
- kérdés: Mi legyen a végeredmény?
- mikor: a prompt nem mondja meg, milyen kimenetet vársz
- opciók: összefoglaló; piszkozat; elemzés; ötletlista; kód
- kulcsszavak: készíts; írj; foglald össze; elemezd; javasolj; magyarázd; generálj; fordítsd

## kozonseg
- kérdés: Kinek szól az eredmény?
- mikor: a szöveg valaki másnak készül, de nincs megadva, kinek
- opciók: nekem; kolléga; vezetőség; külső partner
- kulcsszavak: kinek; olvasó; vezető; kolléga; ügyfél; partner; főnök

## formatum
- kérdés: Milyen formátumban kéred?
- mikor: nincs megadva forma (lista, táblázat, folyó szöveg, email)
- opciók: felsorolás; táblázat; folyó szöveg; email
- kulcsszavak: lista; táblázat; felsorolás; email; pont; bekezdés; formátum

## terjedelem
- kérdés: Mekkora legyen a válasz?
- mikor: nincs megadva a hossz
- opciók: néhány mondat; fél oldal; részletes
- kulcsszavak: mondat; oldal; rövid; részletes; szó; karakter; tömör

## hatter
- kérdés: Milyen háttér kell, amit Claude nem tud?
- mikor: a feladat belső helyzetre, projektre vagy korábbi döntésre épül, de nincs leírva
- opciók: csatolok anyagot; leírom röviden; nincs szükség
- kulcsszavak: projekt; háttér; kontextus; eddig; korábban; csatol
"""


@dataclass
class Item:
    id: str
    question: str = ""
    when: str = ""
    options: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


def author_line(lang: str = "hu") -> str:
    """The notes' author line ("felelos:" / "author:") with the configured author; empty if none."""
    name = str(config.load().get("author") or "").strip()
    key = "author" if lang == "en" else "felelos"
    return f"{key}: {name}\n" if name else ""


def root(vault_path: str) -> Path:
    return Path(vault_path) / layout(vault_path).root


def _templates(lang: str) -> dict[str, str]:
    if lang == "en":
        return {"bank": templates_en.BANK, "tools": default_tools_note("en"), "about_me": templates_en.ABOUT_ME,
                "about_pb": templates_en.ABOUT_PB, "project": templates_en.PROJECT_CARD}
    return {"bank": DEFAULT_BANK, "tools": DEFAULT_TOOLS_NOTE, "about_me": DEFAULT_ABOUT_ME,
            "about_pb": DEFAULT_ABOUT_PB, "project": DEFAULT_PROJECT_CARD}


def ensure(vault_path: str) -> Path:
    """Creates the Prompt Buddy folder, the default question bank and the context cards
    (never overwrites an existing file)."""
    lay = layout(vault_path)
    base = root(vault_path)
    tpl = _templates(lay.lang)
    (base / lay.saved).mkdir(parents=True, exist_ok=True)
    (base / lay.context / lay.projects).mkdir(parents=True, exist_ok=True)
    date = time.strftime("%Y-%m-%d")
    for rel, content in ((Path(lay.bank), tpl["bank"]),
                         (Path(lay.tools), tpl["tools"]),
                         (Path(lay.context) / lay.about_me, tpl["about_me"]),
                         (Path(lay.context) / lay.about_pb, tpl["about_pb"])):
        path = base / rel
        if not path.exists():
            path.write_text(content.replace("{date}", date).replace("{felelos}", author_line(lay.lang)),
                            encoding="utf-8")
    return base


_COMMENT = re.compile(r"<!--.*?-->", re.S)


def _card_body(text: str) -> str:
    """The body without frontmatter and HTML comments (filling hints), without empty lines."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end >= 0:
            text = text[end + 4:]
    text = _COMMENT.sub("", text)
    lines = [ln.rstrip() for ln in text.splitlines()]
    # skip empty section headings (unfilled template)
    out = []
    for n, ln in enumerate(lines):
        if ln.startswith("#"):
            nxt = next((x for x in lines[n + 1:] if x.strip()), "")
            if not nxt or nxt.startswith("#"):
                continue
        if ln.strip():
            out.append(ln)
    return "\n".join(out)


def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f#^\[\]]', "", name).strip(" .") or "Projekt"


def project_card(vault_path: str, project: str) -> Path:
    """Path of the card for the active Claude project (it may not exist yet)."""
    lay = layout(vault_path)
    return ensure(vault_path) / lay.context / lay.projects / f"{_safe_name(project)}.md"


def create_project_card(vault_path: str, project: str) -> Path:
    path = project_card(vault_path, project)
    if not path.exists():
        path.write_text(_templates(layout(vault_path).lang)["project"]
                        .replace("{date}", time.strftime("%Y-%m-%d"))
                        .replace("{felelos}", author_line(layout(vault_path).lang)).replace("{name}", project), encoding="utf-8")
    return path


def load_context(vault_path: str, project: str = "", max_chars: int = CONTEXT_MAX_CHARS) -> str:
    """The context cards' text for the analyser: what the user and Claude already know.

    The general cards (`<context>/*.md`) always, the project card (`<context>/<projects>/`)
    only for the active Claude project. Reads only the layout's context folder.
    """
    base = ensure(vault_path) / layout(vault_path).context
    paths = sorted(base.glob("*.md"))
    if project and (card := project_card(vault_path, project)).exists():
        paths.append(card)
    parts = [f"### Active Claude project\n{project}"] if project else []
    for path in paths:
        try:
            body = _card_body(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        if body:
            parts.append(f"### {path.stem}\n{body}")
    text = "\n\n".join(parts)
    return text[:max_chars]


def load_bank(vault_path: str) -> list[Item]:
    return parse_bank((ensure(vault_path) / layout(vault_path).bank).read_text(encoding="utf-8"))


def default_bank_hu() -> dict[str, Item]:
    """The Hungarian default question bank by id (a Hungarian prompt gets this in an English vault)."""
    return {i.id: i for i in parse_bank(DEFAULT_BANK)}


def parse_bank(text: str) -> list[Item]:
    """Items of a question bank note; accepts Hungarian and English field names."""
    items: list[Item] = []
    cur: Item | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = Item(id=line[3:].strip())
            items.append(cur)
        elif cur is not None and line.lstrip().startswith("- ") and ":" in line:
            key, _, value = line.lstrip()[2:].partition(":")
            key, value = key.strip().lower(), value.strip()
            if key in ("kérdés", "question"):
                cur.question = value
            elif key in ("mikor", "when"):
                cur.when = value
            elif key in ("opciók", "options"):
                cur.options = [o.strip() for o in value.split(";") if o.strip()]
            elif key in ("kulcsszavak", "keywords"):
                cur.keywords = [k.strip().lower() for k in value.split(";") if k.strip()]
    return [i for i in items if i.question]


# -- skill suggestions keyword note -------------------------------------------------
_SURFACES = {"claude-code": frozenset({"claude-code"}), "claude-ai": frozenset({"claude-ai"}),
             "mind": frozenset({"claude-code", "claude-ai"}), "all": frozenset({"claude-code", "claude-ai"})}
_SOURCE = {"manual": "kézi", "generated": "generált"}   # English value -> internal (canonical) value


@dataclass
class ToolNote:
    id: str
    kind: str = "skill"                  # "típus"/"type": skill | command | agent
    surfaces: frozenset[str] = frozenset({"claude-code"})   # "felület"/"surface": claude-code | claude-ai | mind/all
    when_hu: str = ""                    # "mikor"
    when_en: str = ""                    # "when"
    keywords: list[str] = field(default_factory=list)       # "kulcsszavak"/"keywords", separated by semicolons
    source: str = "kézi"                 # "forrás"/"source": kézi | generált (manual | generated)
    builtin: bool = False                # "beépített: igen" / "builtin: yes" – part of Claude Code, not on disk


def load_tool_notes(vault_path: str) -> dict[str, ToolNote]:
    """The skill note's entries by id (in the question bank's format).
    Broken or unknown lines are skipped; the rest of the entry still loads."""
    text = (ensure(vault_path) / layout(vault_path).tools).read_text(encoding="utf-8")
    notes: dict[str, ToolNote] = {}
    cur: ToolNote | None = None
    for line in _COMMENT.sub("", text).splitlines():
        if line.startswith("## "):
            cur = notes.setdefault(line[3:].strip(), ToolNote(id=line[3:].strip()))
        elif cur is not None and line.lstrip().startswith("- ") and ":" in line:
            key, _, value = line.lstrip()[2:].partition(":")
            key, value = key.strip().lower(), value.strip()
            if key in ("típus", "type") and value:
                cur.kind = value.lower()
            elif key in ("felület", "surface") and value.lower() in _SURFACES:
                cur.surfaces = _SURFACES[value.lower()]
            elif key == "mikor":
                cur.when_hu = value
            elif key == "when":
                cur.when_en = value
            elif key in ("kulcsszavak", "keywords"):
                cur.keywords = [k.strip().lower() for k in value.split(";") if k.strip()]
            elif key in ("forrás", "source") and value:
                cur.source = _SOURCE.get(value.lower(), value.lower())
            elif key in ("beépített", "builtin"):
                cur.builtin = value.lower() in ("igen", "yes", "true")
    return notes


def _surface_value(surfaces: frozenset[str]) -> str:
    return next((k for k, v in _SURFACES.items() if v == surfaces), "claude-code")


def append_tool_notes(vault_path: str, notes: list[ToolNote]) -> None:
    """New entries at the end of the note; ids already present are skipped (never overwrites)."""
    existing = load_tool_notes(vault_path)
    en = layout(vault_path).lang == "en"
    blocks = []
    for n in notes:
        if n.id in existing:
            continue
        existing[n.id] = n
        surface = _surface_value(n.surfaces)
        if en:
            source = next((k for k, v in _SOURCE.items() if v == n.source), n.source)
            lines = [f"## {n.id}", f"- type: {n.kind}", f"- surface: {'all' if surface == 'mind' else surface}"]
            if n.builtin:
                lines.append("- builtin: yes")
            lines += [f"- mikor: {n.when_hu}", f"- when: {n.when_en}",
                      f"- keywords: {'; '.join(n.keywords)}", f"- source: {source}"]
        else:
            lines = [f"## {n.id}", f"- típus: {n.kind}", f"- felület: {surface}"]
            if n.builtin:
                lines.append("- beépített: igen")
            lines += [f"- mikor: {n.when_hu}", f"- when: {n.when_en}",
                      f"- kulcsszavak: {'; '.join(n.keywords)}", f"- forrás: {n.source}"]
        blocks.append("\n".join(lines))
    if not blocks:
        return
    path = root(vault_path) / layout(vault_path).tools
    text = path.read_text(encoding="utf-8")
    sep = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
    with path.open("a", encoding="utf-8") as f:
        f.write(sep + "\n\n".join(blocks) + "\n")
