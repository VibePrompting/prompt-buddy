"""Model requests are in English: system prompts, labels and the language instruction.

Run:
    python tests/test_english_prompts.py

No API calls (fake client), temporary settings and log folders.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_en_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import analyzer  # noqa: E402
import completer  # noqa: E402
import lang  # noqa: E402
import usage  # noqa: E402
from tools_catalog import CODE, Tool  # noqa: E402

usage.USAGE_DIR = TMP / "usage"
FAILS: list[str] = []
HU_LETTERS = set("áéíóöőúüűÁÉÍÓÖŐÚÜŰ")
# Hungarian teaching examples that stay on purpose (they show Hungarian-specific behaviour)
ALLOWED = ("csinálj egy szkriptet ami nem mükodik", "nem mükodik", "nem működik",
           "a fájlokat a Dokum", "Dokumentumok mappába")
PROMPT = "Write a short summary of the attached report for my manager"
CFG = dict(config.DEFAULTS, mode="api", vault_path=str(TMP / "vault"))


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeClient:
    def __init__(self) -> None:
        self.messages = self
        self.requests: list[dict] = []

    def with_options(self, **_kw):
        return self

    def create(self, **kw):
        self.requests.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="{}")], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1,
                                                     cache_creation_input_tokens=0, cache_read_input_tokens=0))


def request_text(req: dict) -> str:
    parts = [req.get("system") or ""]
    for m in req.get("messages", []):
        c = m.get("content")
        parts += [c] if isinstance(c, str) else [b.get("text", "") for b in c]
    return "\n".join(parts)


def hungarian_left(text: str) -> str:
    for a in ALLOWED:
        text = text.replace(a, "")
    return "".join(sorted({ch for ch in text if ch in HU_LETTERS}))


def capture() -> dict[str, str]:
    """Every call type once through the fake client -> {kind: request text}."""
    fake = FakeClient()
    orig = analyzer._client
    analyzer._client = lambda: fake
    calls = {
        "score": lambda: analyzer.score(PROMPT, CFG),
        "questions": lambda: analyzer.questions(PROMPT, [], CFG, answered=[]),
        "autofix": lambda: analyzer.autofix(PROMPT, 2, CFG),
        "rewrite": lambda: analyzer.rewrite(PROMPT, {"Who reads it?": "my manager"}, CFG),
        "answer": lambda: analyzer.answer_sentence("Who reads it?", "my manager", CFG),
        "keywords": lambda: analyzer.tool_keywords(Tool("x:y", "skill", "y", "Does things", CODE), CFG),
        "complete": lambda: completer.llm_complete("Please summarise the rep", CFG),
    }
    out = {}
    try:
        for kind, call in calls.items():
            n = len(fake.requests)
            try:
                call()
            except Exception:  # noqa: BLE001 – only the outgoing request matters here
                pass
            out[kind] = request_text(fake.requests[n]) if len(fake.requests) > n else ""
    finally:
        analyzer._client = orig
    return out


def test_requests() -> None:
    print("Outgoing requests")
    reqs = capture()
    check("every call type sent a request", all(reqs.values()), str([k for k, v in reqs.items() if not v]))
    left = {k: hungarian_left(v) for k, v in reqs.items() if hungarian_left(v)}
    check("request text has no Hungarian letters", not left, json.dumps(left, ensure_ascii=False))
    fix = reqs.get("autofix", "")
    check("labels are English", all(lbl in fix for lbl in ("MODE:", "CONTEXT:", "LEVEL:", "ALLOWED CATEGORIES:")),
          fix[:200])


def test_instruction() -> None:
    print("Language instruction")
    hu = lang.instruction("hu")
    check("instruction(hu) asks for Hungarian output", "PROMPT LANGUAGE: Hungarian" in hu and "in Hungarian" in hu, hu)
    check("instruction(en) asks for English output", "in English" in lang.instruction("en"), lang.instruction("en"))
    # vault content (mode, question bank, context) may be in another language: English output anyway
    check("instruction(en) holds even if MODE/CONTEXT text is in another language",
          "even if" in lang.instruction("en") and "MODE" in lang.instruction("en")
          and "CONTEXT" in lang.instruction("en"), lang.instruction("en"))
    check("answer sentence is an imperative instruction, not 'instructive'",
          "imperative" in analyzer.ANSWER_SYSTEM and "instructive" not in analyzer.ANSWER_SYSTEM)
    check("instruction(mixed) keeps the majority language", "majority language" in lang.instruction("mixed"),
          lang.instruction("mixed"))
    check("instruction('') uses the prompt's own language", "the prompt's own language" in lang.instruction(""),
          lang.instruction(""))


def test_rubric_and_prompts() -> None:
    print("System prompts and Jev rubric")
    rubric = json.dumps(analyzer._JEV_QUESTIONS, ensure_ascii=False) + analyzer._JEV_NOTE
    check("Jev rubric English", not hungarian_left(rubric), hungarian_left(rubric))
    check("Jev rubric keeps 5 criteria per dimension",
          all(len(q["criteria"]) == 5 for q in analyzer._JEV_QUESTIONS.values()))
    check("keywords prompt still asks for a Hungarian 'mikor'",
          "mikor" in analyzer.KEYWORDS_SYSTEM and "Hungarian" in analyzer.KEYWORDS_SYSTEM)
    check("completer asks to repeat the LAST WORD", "LAST WORD" in completer.COMPLETE_SYSTEM)
    # measured 2026-11-13: these were the judge's reasons where the old Hungarian prompt won
    q = analyzer.QUESTIONS_SYSTEM
    check("questions: never ask what the prompt already states", "already states" in q)
    check("questions: every option a real answer, no single or filler option",
          "never a single option" in q and "filler" in q)
    check("questions: written to the user, not in Claude's voice", "never in Claude's voice" in q)


def main() -> int:
    test_requests()
    test_instruction()
    test_rubric_and_prompts()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
