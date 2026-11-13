"""Gyorsítótár a kék javaslatok állandó részére (költségcsökkentés 3. lépés, 2026-11-13).

A javításhívás (autofix, Sonnet 5.5) bemenetének nagy része gépelés közben nem változik: a
rendszerutasítás, a nyelvi utasítás, a mód, a kontextuskártyák, a szint és a megengedett
kategóriák. Ez a teszt rögzíti:
  - az autofix felhasználói üzenete két szövegblokk: az állandó rész (gyorsítótár-jelölővel)
    és maga a prompt;
  - két hívás, amelyben csak a prompt más, szó szerint ugyanazt az állandó részt küldi;
  - a többi hívástípus (pontozás, kérdések) kérése nem változott;
  - a költségnapló modellenként helyes gyorsítótár-olvasási árral számol.

Futtatás:
    python tests/test_prompt_cache.py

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

TMP = Path(tempfile.mkdtemp(prefix="pb_cache_"))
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
    print("A javításhívás szerkezete")
    req = fix(P1)
    content = req["messages"][0]["content"]
    check("a felhasználói üzenet két szövegblokk", isinstance(content, list) and len(content) == 2
          and all(b.get("type") == "text" for b in content), repr(content)[:200])
    if not (isinstance(content, list) and len(content) == 2):
        return
    head, tail = content
    check("az első blokkon 5 perces gyorsítótár-jelölő van",
          head.get("cache_control") == {"type": "ephemeral"}, str(head.get("cache_control")))
    check("a második blokkon nincs jelölő", "cache_control" not in tail)
    check("a prompt csak a második blokkban van", P1 in tail["text"] and P1 not in head["text"])
    for label in ("MÓD:", "KONTEXTUS:", "SZINT:", "MEGENGEDETT KATEGÓRIÁK:"):
        check(f"az állandó részben van: {label}", label in head["text"])
    check("a rendszerutasítás változatlan", req["system"] == analyzer.FIX_SYSTEM)

    other = fix(P2)["messages"][0]["content"][0]
    check("más prompt mellett az állandó rész szó szerint ugyanaz", other == head)
    changed = fix(P1, mode="Írás")["messages"][0]["content"][0]
    check("más módnál az állandó rész is más", changed["text"] != head["text"])


def test_other_calls_unchanged() -> None:
    print("A többi hívás nem változott")
    req = call(lambda: analyzer.questions(P1, [], CFG), Q_JSON)
    check("kérdések: a tartalom egyetlen szöveg, jelölő nélkül",
          isinstance(req["messages"][0]["content"], str), repr(req["messages"][0]["content"])[:80])
    req = call(lambda: analyzer.score(P1, CFG), S_JSON)
    check("pontozás: a tartalom egyetlen szöveg, jelölő nélkül",
          isinstance(req["messages"][0]["content"], str), repr(req["messages"][0]["content"])[:80])


def test_cache_prices() -> None:
    print("Gyorsítótár-árak a költségnaplóban")
    m = 10**6
    for model, read in (("claude-sonnet-5-5", 2.0 * 0.05), ("claude-opus-5-5", 4.0 * 0.05),
                        ("claude-haiku-5-5", 0.10 * 0.1), ("claude-haiku-4-5", 1.0 * 0.1)):
        c = usage.cost_usd(model, 0, 0, cache_read=m)
        check(f"{model}: 1 M olvasott token = {read:g} $", abs(c - read) < 1e-9, str(c))
    c = usage.cost_usd("claude-sonnet-5-5", 0, 0, cache_write=m)
    check("írás továbbra is 1,25× a bemeneti árból", abs(c - 2.5) < 1e-9, str(c))
    check("dátumos azonosítónál is a modell olvasási ára",
          abs(usage.cost_usd("claude-sonnet-5-5-20261101", 0, 0, cache_read=m) - 0.1) < 1e-9)


def main() -> int:
    test_autofix_request()
    test_other_calls_unchanged()
    test_cache_prices()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
