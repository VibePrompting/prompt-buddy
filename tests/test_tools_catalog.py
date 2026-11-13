"""A telepített skillek, parancsok és agentek felderítése (tools_catalog.py).

Futtatás:
    python tests/test_tools_catalog.py

Ideiglenes, kitalált ~/.claude mappával fut (a valódihoz nem nyúl).
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tools_catalog  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def skill_md(name: str, desc: str, quoted: bool = True) -> str:
    q = '"' if quoted else ""
    return f"---\nname: {q}{name}{q}\ndescription: {q}{desc}{q}\n---\n\n# {name}\n"


def make_home(broken_plugins: bool = False) -> Path:
    home = Path(tempfile.mkdtemp(prefix="pb_catalog_"))
    c = home / ".claude"
    cache = c / "plugins" / "cache" / "mkt"
    new, old_ver, other = cache / "superpowers" / "7.0.2", cache / "superpowers" / "7.0.0", cache / "old" / "1.0"
    write(new / "skills" / "brainstorming" / "SKILL.md", skill_md("brainstorming", "Use before creative work"))
    write(new / "skills" / "writing-plans" / "SKILL.md", skill_md("writing-plans", "Plans", quoted=False))
    write(new / "commands" / "x.md", skill_md("x", "A command"))
    write(new / "agents" / "y.md", skill_md("y", "An agent"))
    write(old_ver / "skills" / "brainstorming" / "SKILL.md", skill_md("brainstorming", "OLD"))
    write(other / "skills" / "gone" / "SKILL.md", skill_md("gone", "disabled plugin"))
    plugins = {"version": 2, "plugins": {
        "superpowers@mkt": [{"installPath": str(new), "version": "7.0.2"}],
        "old@mkt": [{"installPath": str(other), "version": "1.0"}]}}
    write(c / "plugins" / "installed_plugins.json", "{not json" if broken_plugins else json.dumps(plugins))
    write(c / "settings.json", json.dumps({"enabledPlugins": {"superpowers@mkt": True, "old@mkt": False}}))
    write(c / "skills" / "sajat" / "SKILL.md", skill_md("sajat", "Saját skill"))
    write(c / "skills" / "nofront" / "SKILL.md", "# csak cím\n")
    write(c / "commands" / "c.md", skill_md("c", "Saját parancs"))
    write(c / "agents" / "a.md", skill_md("a", "Saját agent"))
    for uuid in ("u1", "u2", "u3"):
        write(c / "skills" / "synced" / uuid / "docx" / "SKILL.md", skill_md("docx", "Word documents"))
    return home


def by_id(tools) -> dict:
    return {t.id: t for t in tools}


def test_plugin_skills(tools) -> None:
    print("Plugin-skillek")
    ids = [t.id for t in tools]
    check("superpowers:brainstorming pontosan egyszer", ids.count("superpowers:brainstorming") == 1, str(ids))
    t = by_id(tools).get("superpowers:brainstorming")
    check("a friss verzió leírása, skill, csak Claude Code",
          t is not None and t.description == "Use before creative work" and t.kind == "skill"
          and t.surfaces == frozenset({"claude-code"}) and t.name == "brainstorming", repr(t))
    check("kikapcsolt plugin eleme nincs", "old:gone" not in ids and "gone" not in ids)


def test_plugin_commands_agents(tools) -> None:
    print("Plugin-parancsok és -agentek")
    d = by_id(tools)
    check("parancs", d.get("superpowers:x") is not None and d["superpowers:x"].kind == "command")
    check("agent", d.get("superpowers:y") is not None and d["superpowers:y"].kind == "agent")


def test_user_items(tools) -> None:
    print("Saját elemek")
    d = by_id(tools)
    check("saját skill", d.get("sajat") is not None and d["sajat"].kind == "skill")
    check("saját parancs", d.get("c") is not None and d["c"].kind == "command")
    check("saját agent", d.get("a") is not None and d["a"].kind == "agent")
    check("a synced mappa nem saját skill", "synced" not in d and "docx" not in d)


def test_synced_dedup(tools) -> None:
    print("Szinkronizált claude.ai-skillek")
    docs = [t for t in tools if t.name == "docx"]
    check("egyszer szerepel", len(docs) == 1, str(docs))
    if docs:
        check("azonosító és felületek", docs[0].id == "anthropic-skills:docx"
              and docs[0].surfaces == frozenset({"claude-code", "claude-ai"}), repr(docs[0]))


def test_frontmatter(tools) -> None:
    print("Frontmatter")
    d = by_id(tools)
    check("idézőjel nélküli érték", d.get("superpowers:writing-plans") is not None
          and d["superpowers:writing-plans"].description == "Plans")
    check("frontmatter nélkül: mappanév, üres leírás",
          d.get("nofront") is not None and d["nofront"].description == "", repr(d.get("nofront")))


def test_broken_files() -> None:
    print("Sérült fájlok")
    try:
        tools = tools_catalog.discover(make_home(broken_plugins=True))
        ok = True
    except Exception as exc:  # noqa: BLE001
        tools, ok = [], False
        print("   ", exc)
    check("hibás installed_plugins.json: nincs kivétel", ok)
    d = by_id(tools)
    check("a saját és a szinkronizált elemek megvannak", "sajat" in d and "anthropic-skills:docx" in d)
    check("plugin-elem nincs", not any(i.startswith("superpowers:") for i in d))


def test_cached() -> None:
    print("Gyorsítótár")
    home = make_home()
    a = tools_catalog.cached(home)
    write(home / ".claude" / "skills" / "uj" / "SKILL.md", skill_md("uj", "új"))
    b = tools_catalog.cached(home)
    check("percen belül ugyanaz a lista", a is b)
    c = tools_catalog.cached(home, max_age=0)
    check("lejárt gyorsítótár: újra felderít", "uj" in by_id(c))


def main() -> int:
    tools = tools_catalog.discover(make_home())
    test_plugin_skills(tools)
    test_plugin_commands_agents(tools)
    test_user_items(tools)
    test_synced_dedup(tools)
    test_frontmatter(tools)
    test_broken_files()
    test_cached()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
