"""A gépen telepített skillek, slash commandok és agentek felderítése (a skill-ajánlóhoz).

Források (~/.claude):
  - plugin-elemek: plugins/installed_plugins.json (az aktuális installPath) és a settings.json
    enabledPlugins (csak a bekapcsoltak) → <installPath>/skills/*/SKILL.md, commands/*.md,
    agents/*.md; azonosító: "<plugin>:<név>", csak Claude Code-ban;
  - saját elemek: skills/*/SKILL.md (a synced kivételével), commands/*.md, agents/*.md;
  - a claude.ai-ról szinkronizált skillek: skills/synced/*/<név>/SKILL.md, név szerint egyszer;
    Claude Code-ban "anthropic-skills:<név>", a claude.ai-on is elérhetők.
A beépített Claude Code-parancsok és -agentek nincsenek a lemezen (a vault-jegyzet sorolja fel).
Hibás vagy olvashatatlan fájl kimarad; a felderítés soha nem dob kivételt.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

CODE = frozenset({"claude-code"})
BOTH = frozenset({"claude-code", "claude-ai"})


@dataclass(frozen=True)
class Tool:
    id: str                    # "superpowers:brainstorming", "anthropic-skills:docx", saját: "név"
    kind: str                  # "skill" | "command" | "agent"
    name: str                  # rövid név: "brainstorming", "docx"
    description: str
    surfaces: frozenset[str]   # {"claude-code"} vagy {"claude-code", "claude-ai"}


def _frontmatter(path: Path) -> dict[str, str] | None:
    """Az első --- … --- blokk `kulcs: érték` sorai (YAML-csomag nélkül); olvasási hibánál None."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    lines = text.splitlines()
    out: dict[str, str] = {}
    if not lines or lines[0].strip() != "---":
        return out
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, sep, value = line.partition(":")
        if sep and key.strip() and not key.startswith((" ", "\t")):
            out[key.strip().lower()] = value.strip().strip('"').strip("'")
    return out


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _items(base: Path, prefix: str, surfaces: frozenset[str], skip_dirs: frozenset[str] = frozenset()) -> list[Tool]:
    """A base alatti skills/*/SKILL.md, commands/*.md és agents/*.md elemek."""
    found: list[Tool] = []
    sources = [("skill", p, p.parent.name) for p in sorted(base.glob("skills/*/SKILL.md"))
               if p.parent.name not in skip_dirs]
    sources += [(kind, p, p.stem) for kind, folder in (("command", "commands"), ("agent", "agents"))
                for p in sorted(base.glob(f"{folder}/*.md"))]
    for kind, path, fallback in sources:
        meta = _frontmatter(path)
        if meta is None:
            continue
        name = meta.get("name") or fallback
        found.append(Tool(prefix + name, kind, name, meta.get("description", ""), surfaces))
    return found


def _plugin_tools(claude: Path) -> list[Tool]:
    installed = _load_json(claude / "plugins" / "installed_plugins.json").get("plugins", {})
    enabled = _load_json(claude / "settings.json").get("enabledPlugins", {})
    tools: list[Tool] = []
    if not isinstance(installed, dict) or not isinstance(enabled, dict):
        return tools
    for key, entries in installed.items():
        if enabled.get(key) is not True or not isinstance(entries, list) or not entries:
            continue
        path = entries[-1].get("installPath") if isinstance(entries[-1], dict) else None
        if path:
            tools += _items(Path(path), key.split("@")[0] + ":", CODE)
    return tools


def _synced_tools(claude: Path) -> list[Tool]:
    seen: dict[str, Tool] = {}
    for path in sorted((claude / "skills" / "synced").glob("*/*/SKILL.md")):
        meta = _frontmatter(path)
        if meta is None:
            continue
        name = meta.get("name") or path.parent.name
        seen.setdefault(name, Tool("anthropic-skills:" + name, "skill", name, meta.get("description", ""), BOTH))
    return list(seen.values())


def discover(home: Path) -> list[Tool]:
    claude = home / ".claude"
    tools = _plugin_tools(claude) + _items(claude, "", CODE, frozenset({"synced"})) + _synced_tools(claude)
    unique: dict[str, Tool] = {}
    for t in tools:
        unique.setdefault(t.id, t)
    return list(unique.values())


_cache: dict[Path, tuple[float, list[Tool]]] = {}


def cached(home: Path | None = None, max_age: float = 60.0) -> list[Tool]:
    """discover(), de legfeljebb max_age másodpercenként egyszer (nem leütésenként)."""
    home = home or Path.home()
    hit = _cache.get(home)
    if hit and time.monotonic() - hit[0] < max_age:
        return hit[1]
    tools = discover(home)
    _cache[home] = (time.monotonic(), tools)
    return tools
