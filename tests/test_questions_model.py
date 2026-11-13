"""A kérdések saját modellje (költségcsökkentés 2. lépés, 2026-11-12).

A Haiku 5.5 mérésen a kérdésekben jobb és kb. 6× olcsóbb volt a Haiku 4.5-nél, de 38-ból 10-szer
a 700 tokenes korlátba ütközött (levágott válasz, nincs kérdés). Ez a teszt rögzíti:
  - a kérdések a `questions_model`-t használják, ha nincs, az `analyze_model`-t;
  - a pontozás továbbra is az `analyze_model`-en fut;
  - a Haiku 5.5 low effortot kap, a Haiku 4.5 (nem fogadja el) nem;
  - a kérdéshívás kimeneti korlátja elég a Haiku 5.5-nek.

Futtatás:
    python tests/test_questions_model.py

API nélkül, hamis klienssel, ideiglenes beállítás- és naplómappával.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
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
    print("Modellválasztás")
    req = call(questions, Q_JSON, {**base, "questions_model": "claude-haiku-5-5"})
    check("a kérdések a questions_model-t használják", req["model"] == "claude-haiku-5-5", req["model"])
    req = call(questions, Q_JSON, base)
    check("questions_model nélkül az analyze_model marad", req["model"] == "claude-haiku-4-5", req["model"])
    req = call(score, S_JSON, {**base, "questions_model": "claude-haiku-5-5"})
    check("a pontozás továbbra is az analyze_model-en fut", req["model"] == "claude-haiku-4-5", req["model"])

    d = config.DEFAULTS
    check("alapból a kérdések Haiku 5.5-ön", d.get("questions_model") == "claude-haiku-5-5",
          str(d.get("questions_model")))
    check("alapból a pontozás és a javítás nem változott",
          (d["analyze_model"], d["rewrite_model"]) == ("claude-haiku-4-5", "claude-sonnet-5-5"))

    print("Effort és kimeneti korlát")
    req = call(questions, Q_JSON, {**base, "questions_model": "claude-haiku-5-5"})
    eff = req.get("output_config", {}).get("effort")
    check("a Haiku 5.5 low effortot kap a kérdéseknél", eff == "low", str(eff))
    check("a kérdések kimeneti korlátja legalább 1500 token", req["max_tokens"] >= 1500, str(req["max_tokens"]))
    req = call(questions, Q_JSON, base)
    check("a Haiku 4.5 nem kap effortot (nem fogadja el)",
          "effort" not in req.get("output_config", {}), str(req.get("output_config")))
    req = call(score, S_JSON, base)
    check("a pontozás kérése nem változott (nincs effort)",
          "effort" not in req.get("output_config", {}) and req["max_tokens"] == 120, str(req))

    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
