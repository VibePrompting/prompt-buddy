"""Reading the user's own notes for context: only the folders the user allowed, only short excerpts.

The index holds each note's title, frontmatter aliases and tags and its headings (no body), and is
refreshed by file modification time. A prompt's words are matched against it locally (no model
call): Hungarian suffixes are tolerated by comparing a common word start. From the best notes only
the decision / assumption / open-question sections (or else the paragraphs with the prompt's words)
are cut out, capped, so the provider gets a few hundred characters instead of whole notes.

Never read: folders that are not allowed, Prompt Buddy's own generated folders and notes, and
cloud-only (OneDrive "online only") files, which would start a download.
"""

from __future__ import annotations

import functools
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import vault

PREFIX = 5               # two words match if equal, or if both are this long and start the same
MAX_NOTES = 3
RESCAN_S = 2.0           # the disk is re-checked at most this often (a deep round is ~1/s)
BLOCK_CHARS = 1500       # the whole block sent with a prompt, at most
HEADER = "### Notes from the user's vault\n"
W_TITLE, W_ALIAS, W_TAG, W_HEADING, W_PROJECT = 3.0, 3.0, 2.0, 1.0, 2.0
CLOUD_ATTRS = 0x400000 | 0x1000      # FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS | FILE_ATTRIBUTE_OFFLINE
# sections worth sending: what was decided, assumed and left open (heading words, accents stripped)
KEY_SECTIONS = ("dontes", "decision", "feltetelez", "assumption", "nyitott", "open question")
STOP = frozenset("""
a az egy es hogy nem van meg mar mint vagy akkor ahol amit ami ezt azt ezzel neki most majd lehet
kell csak igen oke mehet kerem kerlek szia legyen lesz volt vannak ezek azok itt ott mit mi miert
hogyan nekem nalam tobb sok nagyon jol jo
the and for with this that you are please can will would should could from into about what how
why when where which there their then than have has had not but all any our your its was were
""".split())


@dataclass(frozen=True)
class Note:
    path: Path
    folder: str              # the top-level vault folder it lives in
    title: str
    aliases: tuple[str, ...]
    tags: tuple[str, ...]
    headings: tuple[str, ...]
    mtime: float


def _fold(text: str) -> str:
    """Lower case without accents (only for comparing: 'Számlák' -> 'szamlak')."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    """The text's words for matching: folded, at least 3 letters, without stop words, in order."""
    out: list[str] = []
    for w in re.findall(r"[a-z0-9]+", _fold(text)):
        if len(w) >= 3 and not w.isdigit() and w not in STOP and w not in out:
            out.append(w)
    return out


def _cloud_only(path, attrs: int | None = None) -> bool:
    """An OneDrive "online only" file: opening it would start a download."""
    if attrs is None:
        try:
            attrs = os.stat(path).st_file_attributes
        except (OSError, AttributeError):
            return False
    return bool(attrs & CLOUD_ATTRS)


def readable_folders(vault_path: str) -> list[str]:
    """The vault's top-level folders (the choices in Settings)."""
    try:
        return sorted(e.name for e in os.scandir(vault_path) if e.is_dir() and not e.name.startswith("."))
    except OSError:
        return []


def _own_paths(base: Path) -> tuple[set[Path], set[Path]]:
    """Prompt Buddy's own generated folders and notes (both layouts): never read as context."""
    dirs, files = set(), set()
    for lay in (vault.HU, vault.EN):
        root = base / lay.root
        dirs |= {root / d for d in (lay.context, lay.modes, lay.saved, lay.log, lay.weekly)}
        files |= {root / f for f in (lay.bank, lay.tools)}
    return dirs, files


def _frontmatter(text: str) -> tuple[dict[str, list[str]], str]:
    """(fields, body). Only `key: value`, `key: [a, b]` and `- item` lists; a broken block is ignored."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return {}, text
    fields: dict[str, list[str]] = {}
    key = ""
    for line in lines[1:end]:
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            fields[key] = [v.strip(" '\"") for v in val.strip("[]").split(",") if v.strip(" '\"")] if val else []
        elif key and (m := re.match(r"^\s*-\s+(.*)$", line)):
            fields[key].append(m.group(1).strip(" '\""))
    return fields, "\n".join(lines[end + 1:])


def _parse(path: Path, folder: str, mtime: float) -> Note:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = ""                                    # unreadable: known by its title only
    fields, body = _frontmatter(text)
    # the H1 that repeats the title is not a separate heading (it would count the title twice)
    heads = tuple(h for m in re.finditer(r"^#{1,6}\s+(.+)$", body, re.M)
                  if (h := m.group(1).strip()) and _fold(h) != _fold(path.stem))
    return Note(path, folder, path.stem, tuple(fields.get("aliases", ())), tuple(fields.get("tags", ())),
                heads, mtime)


def folders_of(cfg: dict) -> list[str]:
    """The allowed folder names from the settings; anything but a list of texts counts as none
    (a hand-edited config.json must not break the calls or widen what is read)."""
    value = cfg.get("vault_read_folders")
    if not isinstance(value, (list, tuple)):
        return []
    return [f for f in value if isinstance(f, str) and f]


def _top_folder(base: Path, name: str) -> bool:
    """`name` is one top-level folder of the vault: no drive ("C:"), no separator, no "..", and
    its real path (links resolved) sits directly in the vault."""
    if not name or name in (".", "..") or ":" in name or Path(name).name != name:
        return False
    try:
        real = os.path.realpath(base / name)
        return os.path.normcase(os.path.dirname(real)) == os.path.normcase(os.path.realpath(base))
    except (OSError, ValueError):
        return False


class Index:
    """The notes of the allowed folders; each call re-checks modification times (cheap)."""

    def __init__(self, vault_path: str, folders: list[str]) -> None:
        self.base = Path(vault_path)
        self.folders = [f for f in folders if isinstance(f, str) and _top_folder(self.base, f)]
        own_dirs, own_files = _own_paths(self.base)
        self._own_dirs = {os.path.normcase(str(p)) for p in own_dirs}
        self._own_files = {os.path.normcase(str(p)) for p in own_files}
        self._cache: dict[str, Note] = {}
        self._scanned = float("-inf")

    def _scan(self, folder: str, d: str, seen: dict[str, Note]) -> None:
        try:
            entries = list(os.scandir(d))
        except OSError:
            return                                   # a missing or unreadable folder: nothing from it
        for e in entries:
            if e.name.startswith("."):
                continue
            try:
                if e.is_symlink() or e.is_junction():
                    continue                         # a link could lead out of the allowed folder
                if e.is_dir():
                    if os.path.normcase(e.path) not in self._own_dirs:
                        self._scan(folder, e.path, seen)
                    continue
                if not e.name.lower().endswith(".md") or os.path.normcase(e.path) in self._own_files:
                    continue
                st = e.stat()                        # cached by scandir on Windows: no extra disk access
            except OSError:
                continue
            if _cloud_only(e.path, getattr(st, "st_file_attributes", 0)):
                continue
            old = self._cache.get(e.path)
            seen[e.path] = (old if old is not None and old.mtime == st.st_mtime
                            else _parse(Path(e.path), folder, st.st_mtime))

    def notes(self, force: bool = False) -> list[Note]:
        """The notes, sorted by path. The disk is re-checked when RESCAN_S has passed (or `force`)."""
        now = time.monotonic()
        if not force and now - self._scanned < RESCAN_S:
            return [self._cache[k] for k in sorted(self._cache)]
        self._scanned = now
        seen: dict[str, Note] = {}
        for folder in self.folders:
            self._scan(folder, os.path.join(self.base, folder), seen)
        self._cache = seen
        return [seen[k] for k in sorted(seen)]


@dataclass(frozen=True)
class _Keys:
    exact: frozenset[str]
    starts: frozenset[str]


def _keys(texts) -> _Keys:
    ws = {w for t in texts for w in words(t.replace("-", " ").replace("_", " "))}
    return _Keys(frozenset(ws), frozenset(w[:PREFIX] for w in ws if len(w) >= PREFIX))


_WEIGHTS = (W_TITLE, W_ALIAS, W_TAG, W_HEADING)
# the score of a word that hits the fields in a bit set (bit i: field i of _WEIGHTS)
_BITS_SCORE = tuple(sum(w for i, w in enumerate(_WEIGHTS) if b >> i & 1) for b in range(16))


@functools.lru_cache(maxsize=8192)
def _note_keys(note: Note) -> tuple[dict[str, int], dict[str, int], _Keys]:
    """(exact word -> field bits, word start -> field bits, the place's keys for the project)."""
    exact: dict[str, int] = {}
    starts: dict[str, int] = {}
    for i, texts in enumerate(([note.title], note.aliases, note.tags, note.headings)):
        k = _keys(texts)
        for w in k.exact:
            exact[w] = exact.get(w, 0) | 1 << i
        for s in k.starts:
            starts[s] = starts.get(s, 0) | 1 << i
    return exact, starts, _keys([note.folder, note.title])


def _hit(w: str, k: _Keys) -> bool:
    return w in k.exact or (len(w) >= PREFIX and w[:PREFIX] in k.starts)


def rank(notes: list[Note], text: str, project: str = "") -> list[tuple[float, Note]]:
    """Notes that fit the text, best first (only positive scores). Ties: by path, so it is stable."""
    ws = words(text)
    if not ws:
        return []
    pws = words(project)
    probes = [(w, w[:PREFIX] if len(w) >= PREFIX else None) for w in ws]
    out = []
    for n in notes:
        exact, starts, place = _note_keys(n)
        s = 0.0
        for w, start in probes:
            bits = exact.get(w, 0)
            if start is not None:
                bits |= starts.get(start, 0)
            s += _BITS_SCORE[bits]
        if s > 0 and pws and any(_hit(w, place) for w in pws):
            s += W_PROJECT
        if s > 0:
            out.append((s, n))
    out.sort(key=lambda sn: (-sn[0], str(sn[1].path)))
    return out


def _trim(text: str, budget: int) -> str:
    text = text.strip()
    if len(text) <= budget:
        return text
    cut = text[:max(0, budget - 1)]
    nl = cut.rfind("\n")
    return (cut[:nl] if nl > budget // 2 else cut).rstrip() + "…"


def excerpt(note: Note, text: str, budget: int) -> str:
    """The note's decision / assumption / open-question sections; without such sections, the
    paragraphs that contain the text's words. '' if the note cannot be read (any more)."""
    if budget <= 0:
        return ""
    try:
        raw = note.path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    _f, body = _frontmatter(raw)
    sections, head, buf = [], "", []
    for line in body.splitlines():
        m = re.match(r"^#{1,6}\s+(.+)$", line)
        if m:
            sections.append((head, "\n".join(buf).strip()))
            head, buf = m.group(1).strip(), []
        else:
            buf.append(line)
    sections.append((head, "\n".join(buf).strip()))
    keep = [f"{h}:\n{b}" for h, b in sections if h and b and any(k in _fold(h) for k in KEY_SECTIONS)]
    if not keep:
        k = _keys([text])
        keep = [p.strip() for p in re.split(r"\n\s*\n", body)
                if p.strip() and not p.lstrip().startswith("#") and any(_hit(w, k) for w in words(p))]
    return _trim("\n".join(keep), budget)


def context_block(notes: list[Note], text: str) -> str:
    """The block sent with the prompt: a heading, then each note's title and excerpt; at most
    BLOCK_CHARS. The same notes and text give the same block (prompt caching keeps working)."""
    notes = notes[:MAX_NOTES]
    if not notes:
        return ""
    room = BLOCK_CHARS - len(HEADER) - sum(len(n.title) + 7 for n in notes)
    per = max(0, room // len(notes))
    parts = [f"#### {n.title}\n{ex}" for n in notes if (ex := excerpt(n, text, per))]
    if not parts:
        return ""
    return (HEADER + "\n".join(parts))[:BLOCK_CHARS]


STICKY_MARGIN = 1.5      # a new best note replaces the current ones only if it scores this much higher
_indexes: dict[tuple[str, tuple[str, ...]], Index] = {}


def index_for(vault_path: str, folders) -> Index:
    """One index per vault and folder list, shared by the panel and the suggestions."""
    key = (str(vault_path), tuple(sorted(folders_of({"vault_read_folders": folders}))))
    if key not in _indexes:
        _indexes.clear()                 # settings changed: the old index is not needed any more
        _indexes[key] = Index(key[0], list(key[1]))
    return _indexes[key]


def enabled(cfg: dict) -> bool:
    """Reading needs the AI (api mode) and at least one allowed folder."""
    return cfg.get("mode") == "api" and bool(folders_of(cfg))


class Picker:
    """The notes chosen for one prompt. They stay while the user edits (so the block sent with the
    calls, and with it the cached prompt prefix, does not change on every round); a new best note
    replaces them only if it fits clearly better, or if they are gone."""

    def __init__(self) -> None:
        self.current: list[Note] = []

    def reset(self) -> None:
        self.current = []

    def pick(self, index: Index, text: str, project: str = "") -> list[Note]:
        notes = index.notes()
        latest = {n.path: n for n in notes}
        cur = [latest[n.path] for n in self.current if n.path in latest]
        ranked = rank(notes, text, project)
        if not ranked:
            self.current = []                # the prompt is about something else now
            return []
        scores = {n.path: s for s, n in ranked}
        best_score, best = ranked[0]
        cur_best = max((scores.get(n.path, 0.0) for n in cur), default=0.0)
        if not cur or (best.path not in {n.path for n in cur} and best_score >= STICKY_MARGIN * cur_best):
            cur = [n for _, n in ranked[:MAX_NOTES]]
        self.current = cur
        return cur


def block_for(cfg: dict, text: str, project: str = "") -> tuple[str, list[Note]]:
    """One-shot (no stickiness): the block and its notes for `text`; ('', []) when off."""
    if not enabled(cfg):
        return "", []
    notes = [n for _, n in rank(index_for(cfg["vault_path"], folders_of(cfg)).notes(),
                                text, project)[:MAX_NOTES]]
    return context_block(notes, text), notes
