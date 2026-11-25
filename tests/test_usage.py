"""Token and cost log per call type (usage.py) and English as the default language.

Run:
    python tests/test_usage.py

Runs with temporary settings and log folders (the real ones are not touched), without API: a
fake client replaces the Anthropic client.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_usage_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import analyzer  # noqa: E402
import completer  # noqa: E402
import i18n  # noqa: E402
import usage  # noqa: E402

usage.USAGE_DIR = TMP / "cfg" / "usage"
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def clear() -> None:
    if usage.USAGE_DIR.exists():
        for p in usage.USAGE_DIR.glob("*.jsonl"):
            p.unlink()


class FakeClient:
    """Instead of messages.create: fixed text and usage, the request is stored."""

    def __init__(self, text: str, inp: int, out: int, cw: int = 0, cr: int = 0) -> None:
        self.text, self.u = text, SimpleNamespace(input_tokens=inp, output_tokens=out,
                                                  cache_creation_input_tokens=cw,
                                                  cache_read_input_tokens=cr)
        self.messages = self
        self.requests: list[dict] = []

    def with_options(self, **_kw):
        return self

    def create(self, **kw):
        self.requests.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)],
                               stop_reason="end_turn", usage=self.u)


def test_prices() -> None:
    print("Prices and cost calculation")
    check("Haiku 4.5: 1 M in + 1 M out = $6", abs(usage.cost_usd("claude-haiku-4-5", 10**6, 10**6) - 6.0) < 1e-9)
    check("Haiku 5.5 is a tenth: $0.60", abs(usage.cost_usd("claude-haiku-5-5", 10**6, 10**6) - 0.6) < 1e-9)
    check("dated id recognised too", usage.price_of("claude-haiku-4-5-20251001") == (1.0, 5.0))
    check("a different model with a similar name is not mixed up", usage.price_of("claude-haiku-4-55") is None)
    check("unknown model: None", usage.cost_usd("jev-latest", 100, 100) is None)
    c = usage.cost_usd("claude-sonnet-5-5", 0, 0, cache_write=10**6, cache_read=10**6)
    check("cache: write 1.25x, read 0.05x of the input price for Sonnet 5.5",
          abs(c - (2.5 + 0.1)) < 1e-9, str(c))


def test_record_and_summary() -> None:
    print("Logging and summary")
    clear()
    u = SimpleNamespace(input_tokens=1000, output_tokens=50, cache_creation_input_tokens=None,
                        cache_read_input_tokens=None)
    usage.record("score", "claude-haiku-4-5", u, 900, "end_turn")
    usage.record("score", "claude-haiku-4-5", u, 1100, "end_turn")
    usage.record("rewrite", "claude-sonnet-5-5", SimpleNamespace(input_tokens=2000, output_tokens=800), 5000)
    usage.record("complete", "valami-uj-modell", SimpleNamespace(input_tokens=10, output_tokens=5), 300)
    usage.record("questions", "claude-haiku-4-5", None, 10)        # without usage: 0 tokens, does not crash
    rows = usage.read_all()
    check("5 lines", len(rows) == 5, str(len(rows)))
    check("UTC timestamp with a Z suffix", all(r["t_utc"].endswith("Z") for r in rows), rows[0]["t_utc"])
    check("no prompt text in the lines",
          all(set(r) == {"t_utc", "kind", "model", "in", "out", "cache_write", "cache_read",
                         "cost_usd", "ms", "stop"} for r in rows))
    s = usage.summary(30)
    sc = s["kinds"]["score"]
    check("scoring: 2 calls, 2000 in, 100 out", (sc["calls"], sc["in"], sc["out"]) == (2, 2000, 100))
    check("scoring cost 2 x (1000x1 + 50x5) / 1 M", abs(sc["cost_usd"] - 0.0025) < 1e-9, str(sc["cost_usd"]))
    check("mean latency", sc["avg_ms"] == 1000)
    check("order by KINDS", list(s["kinds"]) == ["score", "questions", "rewrite", "complete"],
          str(list(s["kinds"])))
    check("model without a price: counted, but not in the total", s["total"]["unpriced"] == 1
          and s["kinds"]["complete"]["cost_usd"] == 0)
    check("5 calls in total", s["total"]["calls"] == 5)
    text = usage.format_summary(s)
    check("command-line table", "score" in text and "total" in text and "*" in text, text.splitlines()[0])
    # an old line falls out of the 30-day window
    old = {"t_utc": "2020-01-01T00:00:00Z", "kind": "score", "model": "claude-haiku-4-5", "in": 5, "out": 5,
           "cost_usd": 1.0, "ms": 1}
    with (usage.USAGE_DIR / "2020-01.jsonl").open("w", encoding="utf-8") as f:
        f.write(json.dumps(old) + "\n")
    check("a line older than 30 days is left out", usage.summary(30)["kinds"]["score"]["calls"] == 2)
    check("days=None: every line", usage.summary(None)["kinds"]["score"]["calls"] == 3)


def test_fault_tolerance() -> None:
    print("Fault tolerance")
    clear()
    usage.USAGE_DIR.mkdir(parents=True, exist_ok=True)
    (usage.USAGE_DIR / "2026-09.jsonl").write_bytes(b"\xff\xfe nem utf-8 \x81")
    (usage.USAGE_DIR / "2026-10.jsonl").write_text('{"kind": "score", "in": 1}\nfélbe{szakadt\n[1,2]\n',
                                                   encoding="utf-8")
    check("broken file and line: skipped, no crash", len(usage.read_all()) == 1)
    orig = usage.USAGE_DIR
    usage.USAGE_DIR = TMP / "nem-irhato" / "\0rossz"
    try:
        usage.record("score", "claude-haiku-4-5", None, 1)
        check("write error: record() does not raise", True)
    except Exception as exc:          # noqa: BLE001
        check("write error: record() does not raise", False, repr(exc))
    finally:
        usage.USAGE_DIR = orig


def test_call_sites() -> None:
    print("Every call type is logged (fake client)")
    clear()
    orig = analyzer._client
    cfg = {"mode": "api", "analyze_model": "claude-haiku-4-5", "rewrite_model": "claude-sonnet-5-5",
           "complete_model": "claude-haiku-4-5", "score_provider": "haiku"}
    try:
        fake = FakeClient('{"cel": 50, "kontextus": 50, "szerkezet": 50, "konkretsag": 50}', 400, 20)
        analyzer._client = lambda: fake
        analyzer.score("Write a short summary for the team", cfg)
        fake.text = '{"questions": [], "filled": [], "covered": []}'
        analyzer.questions("Write a short summary for the team", [], cfg)
        fake.text = '{"edits": []}'
        analyzer.autofix("Write a short summary for the team", 2, cfg)
        fake.text = "Write a short summary of the release for the team."
        analyzer.rewrite("Write a short summary for the team", {}, cfg)
        fake.text = " team about the release"
        completer.llm_complete("Write a short summary for the", cfg)
        fake.text = '"Keep the public API unchanged."'
        sentence = analyzer.answer_sentence("What must stay the same?", "Public API", cfg, "en")
        fake.text = '{"mikor": "m", "when": "w", "kulcsszavak": ["a", "b"]}'
        from tools_catalog import CODE, Tool
        analyzer.tool_keywords(Tool("x:y", "skill", "y", "desc", CODE), cfg)
        fake.text = '{"items": [{"text": "Make the zip", "score": 80}]}'
        import nextprompt
        nextprompt.suggest("…the answer", {**cfg, "suggest_model": "claude-haiku-5-5"})
        fake.text = '{"picks": [1]}'
        from pathlib import Path as _P
        import vault_reader
        vault_reader.ai_pick({**cfg, "suggest_model": "claude-haiku-5-5"}, "the invoices",
                             [vault_reader.Note(_P("a.md"), "10 A", "Invoices", (), (), (), 0.0)])
    finally:
        analyzer._client = orig
    rows = usage.read_all()
    kinds = [r["kind"] for r in rows]
    check("score, questions, autofix, rewrite, complete, answer, keywords, suggest, notes", kinds == list(usage.KINDS),
          str(kinds))
    check("the answer sentence without quotation marks", sentence == "Keep the public API unchanged.", sentence)
    check("offline the answer is a sentence without AI too",
          analyzer.answer_sentence("What must stay the same?", "Public API.", {"mode": "offline"})
          == "What must stay the same? Public API.")
    check("model per call (fix level 2: Sonnet)",
          [r["model"] for r in rows] == ["claude-haiku-4-5", "claude-haiku-4-5", "claude-sonnet-5-5",
                                         "claude-sonnet-5-5", "claude-haiku-4-5", "claude-haiku-4-5",
                                         "claude-haiku-5-5", "claude-haiku-5-5", "claude-haiku-5-5"],
          str([r["model"] for r in rows]))
    check("the tokens from the answer's usage", all((r["in"], r["out"]) == (400, 20) for r in rows))
    check("the request did not change (no new parameter to the API)",
          all("kind" not in req for req in fake.requests))


def test_english_default() -> None:
    print("English is the primary language")
    check("default setting: en", config.DEFAULTS["ui_lang"] == "en")
    check("English is first in the language picker", list(i18n.LANGS)[0] == "en")
    i18n.set_language("xx")
    check("unknown language code: English", i18n.current() == "en")
    check("the new keys in English", i18n.t("u_score") == "scoring" and "API usage" in i18n.t("s_usage"))
    i18n.set_language("hu")
    check("in Hungarian too", i18n.t("u_score") == "pontozás")
    i18n.set_language("en")
    import promptlog
    check("the #private tag (English) also excludes from the vault", promptlog.is_private("Draft my raise request #private")
          and promptlog.is_private("Ez titkos #privát") and not promptlog.is_private("Write a post"))


def test_settings_label() -> None:
    print("Settings: API usage line (offscreen)")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    clear()
    i18n.set_language("en")
    check("empty log", app.SettingsDialog._usage_label().text() == i18n.t("s_usage_none"))
    usage.record("score", "claude-haiku-4-5", SimpleNamespace(input_tokens=1000, output_tokens=50), 900)
    text = app.SettingsDialog._usage_label().text()
    check("a line per call type and a total", text.startswith("scoring: 1 call(s), 1050 tokens")
          and "Total: 1 call(s)" in text, text.replace("\n", " | "))
    qapp.processEvents()


def main() -> int:
    t0 = time.time()
    test_prices()
    test_record_and_summary()
    test_fault_tolerance()
    test_call_sites()
    test_english_default()
    test_settings_label()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
        return 1
    print(f"ALL OK ({time.time() - t0:.1f} s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
