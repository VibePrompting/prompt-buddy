"""Token- és költségnapló hívástípusonként (usage.py) és az angol alapnyelv.

Futtatás:
    python tests/test_usage.py

Ideiglenes beállítás- és naplómappával fut (a valódiakhoz nem nyúl), API nélkül: az Anthropic
klienst egy hamis kliens helyettesíti.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def clear() -> None:
    if usage.USAGE_DIR.exists():
        for p in usage.USAGE_DIR.glob("*.jsonl"):
            p.unlink()


class FakeClient:
    """A messages.create helyett: rögzített szöveg és usage, a kérést eltárolja."""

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
    print("Árak és költségszámítás")
    check("Haiku 4.5: 1 M be + 1 M ki = 6 $", abs(usage.cost_usd("claude-haiku-4-5", 10**6, 10**6) - 6.0) < 1e-9)
    check("Haiku 5.5 a tizede: 0,60 $", abs(usage.cost_usd("claude-haiku-5-5", 10**6, 10**6) - 0.6) < 1e-9)
    check("dátumos azonosító is felismerve", usage.price_of("claude-haiku-4-5-20251001") == (1.0, 5.0))
    check("hasonló nevű, de más modell nem keveredik", usage.price_of("claude-haiku-4-55") is None)
    check("ismeretlen modell: None", usage.cost_usd("jev-latest", 100, 100) is None)
    c = usage.cost_usd("claude-sonnet-5-5", 0, 0, cache_write=10**6, cache_read=10**6)
    check("gyorsítótár: írás 1,25×, olvasás a Sonnet 5.5-nél 0,05× a bemeneti árból",
          abs(c - (2.5 + 0.1)) < 1e-9, str(c))


def test_record_and_summary() -> None:
    print("Naplózás és összesítés")
    clear()
    u = SimpleNamespace(input_tokens=1000, output_tokens=50, cache_creation_input_tokens=None,
                        cache_read_input_tokens=None)
    usage.record("score", "claude-haiku-4-5", u, 900, "end_turn")
    usage.record("score", "claude-haiku-4-5", u, 1100, "end_turn")
    usage.record("rewrite", "claude-sonnet-5-5", SimpleNamespace(input_tokens=2000, output_tokens=800), 5000)
    usage.record("complete", "valami-uj-modell", SimpleNamespace(input_tokens=10, output_tokens=5), 300)
    usage.record("questions", "claude-haiku-4-5", None, 10)        # usage nélkül: 0 token, nem omlik össze
    rows = usage.read_all()
    check("5 sor", len(rows) == 5, str(len(rows)))
    check("UTC időbélyeg Z jelöléssel", all(r["t_utc"].endswith("Z") for r in rows), rows[0]["t_utc"])
    check("nincs promptszöveg a sorokban",
          all(set(r) == {"t_utc", "kind", "model", "in", "out", "cache_write", "cache_read",
                         "cost_usd", "ms", "stop"} for r in rows))
    s = usage.summary(30)
    sc = s["kinds"]["score"]
    check("pontozás: 2 hívás, 2000 be, 100 ki", (sc["calls"], sc["in"], sc["out"]) == (2, 2000, 100))
    check("pontozás költsége 2 × (1000×1 + 50×5) / 1 M", abs(sc["cost_usd"] - 0.0025) < 1e-9, str(sc["cost_usd"]))
    check("átlagos válaszidő", sc["avg_ms"] == 1000)
    check("sorrend a KINDS szerint", list(s["kinds"]) == ["score", "questions", "rewrite", "complete"],
          str(list(s["kinds"])))
    check("ár nélküli modell: számolva, de az összegben nincs", s["total"]["unpriced"] == 1
          and s["kinds"]["complete"]["cost_usd"] == 0)
    check("összesen 5 hívás", s["total"]["calls"] == 5)
    text = usage.format_summary(s)
    check("parancssori táblázat", "score" in text and "total" in text and "*" in text, text.splitlines()[0])
    # régi sor kiesik a 30 napos ablakból
    old = {"t_utc": "2020-01-01T00:00:00Z", "kind": "score", "model": "claude-haiku-4-5", "in": 5, "out": 5,
           "cost_usd": 1.0, "ms": 1}
    with (usage.USAGE_DIR / "2020-01.jsonl").open("w", encoding="utf-8") as f:
        f.write(json.dumps(old) + "\n")
    check("30 napnál régebbi sor kimarad", usage.summary(30)["kinds"]["score"]["calls"] == 2)
    check("days=None: minden sor", usage.summary(None)["kinds"]["score"]["calls"] == 3)


def test_fault_tolerance() -> None:
    print("Hibatűrés")
    clear()
    usage.USAGE_DIR.mkdir(parents=True, exist_ok=True)
    (usage.USAGE_DIR / "2026-09.jsonl").write_bytes(b"\xff\xfe nem utf-8 \x81")
    (usage.USAGE_DIR / "2026-10.jsonl").write_text('{"kind": "score", "in": 1}\nfélbe{szakadt\n[1,2]\n',
                                                   encoding="utf-8")
    check("sérült fájl és sor: kihagyva, nem omlik össze", len(usage.read_all()) == 1)
    orig = usage.USAGE_DIR
    usage.USAGE_DIR = TMP / "nem-irhato" / "\0rossz"
    try:
        usage.record("score", "claude-haiku-4-5", None, 1)
        check("írási hiba: record() nem dob kivételt", True)
    except Exception as exc:          # noqa: BLE001
        check("írási hiba: record() nem dob kivételt", False, repr(exc))
    finally:
        usage.USAGE_DIR = orig


def test_call_sites() -> None:
    print("Minden hívástípus naplózódik (hamis klienssel)")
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
    finally:
        analyzer._client = orig
    rows = usage.read_all()
    kinds = [r["kind"] for r in rows]
    check("score, questions, autofix, rewrite, complete, answer, keywords", kinds == list(usage.KINDS), str(kinds))
    check("a válasz mondata idézőjelek nélkül", sentence == "Keep the public API unchanged.", sentence)
    check("offline a válasz AI nélkül is mondat",
          analyzer.answer_sentence("What must stay the same?", "Public API.", {"mode": "offline"})
          == "What must stay the same? Public API.")
    check("modell a hívás szerint (javítás 2. szint: Sonnet)",
          [r["model"] for r in rows] == ["claude-haiku-4-5", "claude-haiku-4-5", "claude-sonnet-5-5",
                                         "claude-sonnet-5-5", "claude-haiku-4-5", "claude-haiku-4-5",
                                         "claude-haiku-5-5"],
          str([r["model"] for r in rows]))
    check("a tokenek a válasz usage-éből", all((r["in"], r["out"]) == (400, 20) for r in rows))
    check("a kérés nem változott (nincs új paraméter az API felé)",
          all("kind" not in req for req in fake.requests))


def test_english_default() -> None:
    print("Angol az elsődleges nyelv")
    check("alapbeállítás: en", config.DEFAULTS["ui_lang"] == "en")
    check("a nyelvválasztóban az angol az első", list(i18n.LANGS)[0] == "en")
    i18n.set_language("xx")
    check("ismeretlen nyelvkód: angol", i18n.current() == "en")
    check("az új kulcsok angolul", i18n.t("u_score") == "scoring" and "API usage" in i18n.t("s_usage"))
    i18n.set_language("hu")
    check("magyarul is", i18n.t("u_score") == "pontozás")
    i18n.set_language("en")
    import promptlog
    check("#private címke (angol) is kizár a vaultból", promptlog.is_private("Draft my raise request #private")
          and promptlog.is_private("Ez titkos #privát") and not promptlog.is_private("Write a post"))


def test_settings_label() -> None:
    print("Beállítások: API-használat sora (offscreen)")
    from PySide6.QtWidgets import QApplication
    import app
    qapp = QApplication.instance() or QApplication([])
    clear()
    i18n.set_language("en")
    check("üres napló", app.SettingsDialog._usage_label().text() == i18n.t("s_usage_none"))
    usage.record("score", "claude-haiku-4-5", SimpleNamespace(input_tokens=1000, output_tokens=50), 900)
    text = app.SettingsDialog._usage_label().text()
    check("hívástípusonkénti sor és összesen", text.startswith("scoring: 1 call(s), 1050 tokens")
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
        print(f"{len(FAILS)} HIBA: " + "; ".join(FAILS))
        return 1
    print(f"Minden ellenőrzés sikeres ({time.time() - t0:.1f} mp).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
