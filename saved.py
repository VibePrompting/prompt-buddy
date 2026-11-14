"""Saved prompts: `.md` files in the vault's saved prompts folder (see vault.Layout)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path

import lang
import vault

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f#^\[\]]')


@dataclass
class Saved:
    path: Path
    title: str
    date: str
    body: str


def folder(vault_path: str) -> Path:
    return vault.ensure(vault_path) / vault.layout(vault_path).saved


def _title(text: str) -> str:
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "Prompt")
    words = _ILLEGAL.sub("", first).split()
    title = " ".join(words[:8])[:60].strip(" .")
    return title or "Prompt"


def save(vault_path: str, text: str, score: int | None) -> Path:
    base = folder(vault_path)
    date = time.strftime("%Y-%m-%d")
    stem = f"{date} {_title(text)}"
    path = base / f"{stem}.md"
    n = 2
    while path.exists():
        path = base / f"{stem} ({n}).md"
        n += 1
    # minimum of the vault convention; `tipus: prompt` is not yet on the convention's list (open question)
    en = vault.layout(vault_path).lang == "en"
    front = ["---", f"tags: [prompt-buddy, {'saved-prompt' if en else 'mentett-prompt'}]",
             f"created: {date}", *vault.author_line("en" if en else "hu").splitlines(), "aliases: []",
             "type: prompt" if en else "tipus: prompt"]
    if score is not None:
        front.append(f"{'score' if en else 'pontszam'}: {score}")
    if code := lang.detect(text):
        front.append(f"{'language' if en else 'nyelv'}: {code}")   # hu / en / mixed – searchable and filterable
    front += ["---", ""]
    path.write_text("\n".join(front) + text.strip() + "\n", encoding="utf-8")
    return path


def _strip_front(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta = {}
    for ln in text[3:end].splitlines():
        k, sep, v = ln.partition(":")
        if sep:
            meta[k.strip()] = v.strip()
    return meta, text[end + 4:].lstrip("\n")


def list_all(vault_path: str) -> list[Saved]:
    items = []
    for p in sorted(folder(vault_path).glob("*.md"), key=lambda p: p.stat().st_mtime,
                    reverse=True):
        try:
            meta, body = _strip_front(p.read_text(encoding="utf-8"))
        except OSError:
            continue
        items.append(Saved(path=p, title=p.stem,
                           date=meta.get("created") or meta.get("datum", ""), body=body.strip()))
    return items
