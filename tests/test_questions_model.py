"""The questions' own model (cost reduction step 2, 2026-11-12).

In the measurement Haiku 5.5 was better and about 6x cheaper than Haiku 4.5 for questions, but 10
out of 38 times it hit the 700-token limit (truncated answer, no questions). This test pins:
  - questions use `questions_model`, falling back to `analyze_model`;
  - scoring still runs on `analyze_model`;
  - Haiku 5.5 gets low effort, Haiku 4.5 (which does not accept it) does not;
  - the question call's output limit is enough for Haiku 5.5.

Run:
    python tests/test_questions_model.py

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

TMP = Path(tempfile.mkdtemp(prefix="pb_qmodel_"))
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


Q_JSON = '{"questions": [], "filled": [], "covered": []}'
S_JSON = '{"cel": 50, "kontextus": 50, "szerkezet": 50, "konkretsag": 50}'
PROMPT = "Write a short summary of the release for the team"


def call(fn, text, cfg):
    fake = FakeClient(text)
    orig = analyzer._client
    analyzer._client = lambda: fake
    try:
        fn(PROMPT, cfg)
    finally:
        analyzer._client = orig
    return fake.requests[-1]


def questions(prompt, cfg):
    return analyzer.questions(prompt, [], cfg)


def score(prompt, cfg):
    return analyzer.score(prompt, cfg)


def main() -> int:
    base = {"mode": "api", "analyze_model": "claude-haiku-4-5", "rewrite_model": "claude-sonnet-5-5",
            "score_provider": "haiku"}
    print("Model choice")
    req = call(questions, Q_JSON, {**base, "questions_model": "claude-haiku-5-5"})
    check("questions use questions_model", req["model"] == "claude-haiku-5-5", req["model"])
    req = call(questions, Q_JSON, base)
    check("without questions_model analyze_model stays", req["model"] == "claude-haiku-4-5", req["model"])
    req = call(score, S_JSON, {**base, "questions_model": "claude-haiku-5-5"})
    check("scoring still runs on analyze_model", req["model"] == "claude-haiku-4-5", req["model"])

    d = config.DEFAULTS
    check("by default questions run on Haiku 5.5", d.get("questions_model") == "claude-haiku-5-5",
          str(d.get("questions_model")))
    check("by default scoring and fixes did not change",
          (d["analyze_model"], d["rewrite_model"]) == ("claude-haiku-4-5", "claude-sonnet-5-5"))

    print("Effort and output limit")
    req = call(questions, Q_JSON, {**base, "questions_model": "claude-haiku-5-5"})
    eff = req.get("output_config", {}).get("effort")
    check("Haiku 5.5 gets low effort for questions", eff == "low", str(eff))
    check("the questions' output limit is at least 1500 tokens", req["max_tokens"] >= 1500, str(req["max_tokens"]))
    req = call(questions, Q_JSON, base)
    check("Haiku 4.5 gets no effort (it does not accept it)",
          "effort" not in req.get("output_config", {}), str(req.get("output_config")))
    req = call(score, S_JSON, base)
    check("the scoring request did not change (no effort)",
          "effort" not in req.get("output_config", {}) and req["max_tokens"] == 120, str(req))

    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
