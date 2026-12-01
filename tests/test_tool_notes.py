"""The skill suggestions keyword note in the vault (vault.py, tools_default.py).

Run:
    python tests/test_tool_notes.py

Runs with a temporary vault folder (the real one is not touched).
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import lang  # noqa: E402
import tools_default  # noqa: E402
import vault  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


SAMPLE = """# Skill-ajánló

## superpowers:brainstorming
- típus: skill
- felület: claude-code
- mikor: Új funkció, terv vagy ötlet kidolgozása előtt.
- when: Before building a feature or plan.
- kulcsszavak: terv; ötlet; tervezés; új funkció; brainstorm; design
- forrás: kézi

## anthropic-skills:docx
- típus: skill
- felület: mind
- kulcsszavak: word; docx

## Explore
- típus: agent
- beépített: igen
- kulcsszavak: keresd meg; find

## hibas
ez egy kulcs nélküli sor
- ismeretlen: valami
- kulcsszavak:
- mikor: Ettől még betöltődik.
"""

SUPERPOWERS = ("brainstorming", "diagnosing-superpowers", "dispatching-parallel-agents", "executing-plans",
               "finishing-a-development-branch", "receiving-code-review", "requesting-code-review",
               "subagent-driven-development", "systematic-debugging", "test-driven-development",
               "using-git-worktrees", "using-superpowers", "verification-before-completion",
               "writing-plans", "writing-skills")
SYNCED = ("built-in-browser", "chrome-browser", "computer-use", "deep-research", "docs",
          "docx", "google-workspace", "grill-me", "import-memory", "morning",
          "obsidian-export", "pdf", "pptx", "skill-creator", "xlsx")
BUILTIN_CMDS = ("code-review", "simplify", "security-review", "init", "loop", "schedule", "claude-api", "run",
                "fewer-permission-prompts", "update-config")
BUILTIN_AGENTS = ("Explore", "Plan", "general-purpose")


def note_path(tmp: Path) -> Path:
    return vault.root(str(tmp)) / vault.TOOLS_NOTE


def test_ensure_creates_note() -> None:
    print("Creation")
    tmp = Path(tempfile.mkdtemp(prefix="pb_tnotes_"))
    (tmp / vault.HU.root).mkdir()   # Hungarian vault layout
    vault.ensure(str(tmp))
    p = note_path(tmp)
    check("the note is created", p.exists())
    p.write_text(SAMPLE, encoding="utf-8")
    vault.ensure(str(tmp))
    check("an existing note is not overwritten", p.read_text(encoding="utf-8") == SAMPLE)


def test_parse_and_bad_lines() -> None:
    print("Reading")
    tmp = Path(tempfile.mkdtemp(prefix="pb_tnotes_"))
    (tmp / vault.HU.root).mkdir()   # Hungarian vault layout
    vault.ensure(str(tmp))
    note_path(tmp).write_text(SAMPLE, encoding="utf-8")
    notes = vault.load_tool_notes(str(tmp))
    b = notes.get("superpowers:brainstorming")
    check("entry read", b is not None and b.kind == "skill" and b.surfaces == frozenset({"claude-code"})
          and b.when_hu.startswith("Új funkció") and b.when_en.startswith("Before") and b.source == "kézi"
          and b.keywords[:2] == ["terv", "ötlet"] and "új funkció" in b.keywords, repr(b))
    d = notes.get("anthropic-skills:docx")
    check("felület: mind → both surfaces", d is not None and d.surfaces == frozenset({"claude-code", "claude-ai"}))
    e = notes.get("Explore")
    check("beépített: igen (builtin)", e is not None and e.builtin and e.kind == "agent")
    h = notes.get("hibas")
    check("loads despite broken lines", h is not None and h.keywords == [] and h.when_hu.startswith("Ettől"),
          repr(h))
    check("defaults: manual, not built in", b is not None and not b.builtin)


def test_append() -> None:
    print("Appending")
    tmp = Path(tempfile.mkdtemp(prefix="pb_tnotes_"))
    (tmp / vault.HU.root).mkdir()   # Hungarian vault layout
    vault.ensure(str(tmp))
    note_path(tmp).write_text(SAMPLE, encoding="utf-8")
    vault.append_tool_notes(str(tmp), [
        vault.ToolNote(id="uj:egy", when_hu="Egy.", when_en="One.", keywords=["egy", "one"], source="generált"),
        vault.ToolNote(id="uj:ketto", kind="command", keywords=["kettő"], source="generált"),
        vault.ToolNote(id="superpowers:brainstorming", keywords=["felülírás"], source="generált")])
    text = note_path(tmp).read_text(encoding="utf-8")
    check("existing content unchanged", text.startswith(SAMPLE))
    notes = vault.load_tool_notes(str(tmp))
    check("the new ones read back, marked as generated",
          notes.get("uj:egy") is not None and notes["uj:egy"].source == "generált"
          and notes["uj:egy"].keywords == ["egy", "one"] and notes.get("uj:ketto") is not None
          and notes["uj:ketto"].kind == "command")
    check("an existing id is not written again", text.count("## superpowers:brainstorming") == 1
          and "felülírás" not in text)


def test_default_note_complete() -> None:
    print("The default note is complete")
    tmp = Path(tempfile.mkdtemp(prefix="pb_tnotes_"))
    (tmp / vault.HU.root).mkdir()   # Hungarian vault layout
    vault.ensure(str(tmp))
    notes = vault.load_tool_notes(str(tmp))
    want = ([f"superpowers:{s}" for s in SUPERPOWERS] + ["frontend-design:frontend-design"]
            + [f"anthropic-skills:{s}" for s in SYNCED] + list(BUILTIN_CMDS) + list(BUILTIN_AGENTS))
    missing = [w for w in want if w not in notes]
    check("every expected item is present", not missing, str(missing))
    weak = [n.id for n in notes.values()
            if not (n.when_hu and n.when_en and len(n.keywords) >= 4
                    and any(lang.detect(k) == "hu" or any(c in k for c in "áéíóöőúüű") for k in n.keywords)
                    and any(k.isascii() for k in n.keywords))]
    check("each has mikor/when and ≥4 keywords in mixed languages", not weak, str(weak))
    check("synced skills on both surfaces",
          all(notes[f"anthropic-skills:{s}"].surfaces == frozenset({"claude-code", "claude-ai"})
              for s in SYNCED if f"anthropic-skills:{s}" in notes))
    check("no company-specific skills in the default note",
          not any(i in notes for i in ("anthropic-skills:nbo-automation", "anthropic-skills:ax2009-po-rogzites")))
    check("built-ins are marked", all(notes[i].builtin for i in BUILTIN_CMDS + BUILTIN_AGENTS if i in notes))
    check("built-in agents have type agent", all(notes[i].kind == "agent" for i in BUILTIN_AGENTS if i in notes))
    check("built-in commands have type command", all(notes[i].kind == "command" for i in BUILTIN_CMDS if i in notes))
    check("frontmatter: tipus: utmutato", "tipus: utmutato" in tools_default.DEFAULT_TOOLS_NOTE)


def main() -> int:
    test_ensure_creates_note()
    test_parse_and_bad_lines()
    test_append()
    test_default_note_complete()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
