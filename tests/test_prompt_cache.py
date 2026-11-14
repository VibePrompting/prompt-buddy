"""Cache for the fixed part of the blue suggestions (cost reduction step 3, 2026-11-13).

Most of the fix call's (autofix, Sonnet 5.5) input does not change while typing: the system
prompt, the language instruction, the mode, the context cards, the level and the allowed
categories. This test pins:
  - the autofix user message is two text blocks: the fixed part (with a cache marker)
    and the prompt itself;
  - two calls that differ only in the prompt send the fixed part verbatim the same;
  - the other call types' requests (scoring, questions) did not change;
  - the cost log uses the correct per-model cache-read price.

Run:
    python tests/test_prompt_cache.py

Without API, with a fake client, temporary settings and log folders.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_cache_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import analyzer  # noqa: E402
import usage  # noqa: E402

usage.USAGE_DIR = TMP / "cfg" / "usage"
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeClient:
    def __init__(self, text: str) -> None:
        self.text = text
        self.messages = self
        self.requests: list[dict] = []

    def with_options(self, **_kw):
        return self

    def create(self, **kw):
        self.requests.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)],
                               stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=10, output_tokens=10,
                                                     cache_creation_input_tokens=0,
                                                     cache_read_input_tokens=0))


FIX_JSON = '{"edits": []}'
Q_JSON = '{"questions": [], "filled": [], "covered": []}'
S_JSON = '{"cel": 50, "kontextus": 50, "szerkezet": 50, "konkretsag": 50}'
CFG = {"mode": "api", "analyze_model": "claude-haiku-4-5", "rewrite_model": "claude-sonnet-5-5",
       "questions_model": "claude-haiku-5-5", "score_provider": "haiku", "fix_spelling": True}
P1 = "Write a short summary of the release for the team"
P2 = "Write a short summary of the release for the whole team, with the main risks"


def call(fn, text):
    fake = FakeClient(text)
    orig = analyzer._client
    analyzer._client = lambda: fake
    try:
        fn()
    finally:
        analyzer._client = orig
    return fake.requests[-1]


def fix(prompt, level=2, mode="Kódolás", context="Projekt: Prompt Buddy"):
    return call(lambda: analyzer.autofix(prompt, level, CFG, context=context, mode=mode), FIX_JSON)


def test_autofix_request() -> None:
    print("Structure of the fix call")
    req = fix(P1)
    content = req["messages"][0]["content"]
    check("the user message is two text blocks", isinstance(content, list) and len(content) == 2
          and all(b.get("type") == "text" for b in content), repr(content)[:200])
    if not (isinstance(content, list) and len(content) == 2):
        return
    head, tail = content
    check("the first block has a 5-minute cache marker",
          head.get("cache_control") == {"type": "ephemeral"}, str(head.get("cache_control")))
    check("the second block has no marker", "cache_control" not in tail)
    check("the prompt is only in the second block", P1 in tail["text"] and P1 not in head["text"])
    for label in ("MODE:", "CONTEXT:", "LEVEL:", "ALLOWED CATEGORIES:"):
        check(f"in the fixed part: {label}", label in head["text"])
    check("the system prompt is unchanged", req["system"] == analyzer.FIX_SYSTEM)

    other = fix(P2)["messages"][0]["content"][0]
    check("with another prompt the fixed part is verbatim the same", other == head)
    changed = fix(P1, mode="Írás")["messages"][0]["content"][0]
    check("with another mode the fixed part differs too", changed["text"] != head["text"])


def test_other_calls_unchanged() -> None:
    print("The other calls did not change")
    req = call(lambda: analyzer.questions(P1, [], CFG), Q_JSON)
    check("questions: the content is one text, without a marker",
          isinstance(req["messages"][0]["content"], str), repr(req["messages"][0]["content"])[:80])
    req = call(lambda: analyzer.score(P1, CFG), S_JSON)
    check("scoring: the content is one text, without a marker",
          isinstance(req["messages"][0]["content"], str), repr(req["messages"][0]["content"])[:80])


def test_cache_prices() -> None:
    print("Cache prices in the cost log")
    m = 10**6
    for model, read in (("claude-sonnet-5-5", 2.0 * 0.05), ("claude-opus-5-5", 4.0 * 0.05),
                        ("claude-haiku-5-5", 0.10 * 0.1), ("claude-haiku-4-5", 1.0 * 0.1)):
        c = usage.cost_usd(model, 0, 0, cache_read=m)
        check(f"{model}: 1 M olvasott token = {read:g} $", abs(c - read) < 1e-9, str(c))
    c = usage.cost_usd("claude-sonnet-5-5", 0, 0, cache_write=m)
    check("writing is still 1.25x the input price", abs(c - 2.5) < 1e-9, str(c))
    check("the model's read price for a dated id too",
          abs(usage.cost_usd("claude-sonnet-5-5-20261101", 0, 0, cache_read=m) - 0.1) < 1e-9)


def main() -> int:
    test_autofix_request()
    test_other_calls_unchanged()
    test_cache_prices()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
