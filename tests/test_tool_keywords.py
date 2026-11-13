"""C) Automatikus kulcsszavak új skillekhez (kapcsolható, Haiku 5.5): analyzer.tool_keywords,
missing_tools, fill_tool_keywords, a beállítás.

Futtatás:
    python tests/test_tool_keywords.py

API nélkül, hamis klienssel, ideiglenes beállítás-, napló- és vault-mappával.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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

TMP = Path(tempfile.mkdtemp(prefix="pb_tkw_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"
config.save({**config.load(), "ui_lang": "hu"})   # ezek a tesztek a magyar vault-elrendezést feltételezik

import analyzer  # noqa: E402
import tools_catalog  # noqa: E402
import usage  # noqa: E402
import vault  # noqa: E402
from tools_catalog import BOTH, CODE, Tool  # noqa: E402

usage.USAGE_DIR = TMP / "cfg" / "usage"
FAILS: list[str] = []
OUT = json.dumps({"mikor": "Videók vágásakor.", "when": "When editing videos.",
                  "kulcsszavak": ["videó", "vágás", "video", "edit", "klip", "clip"]})


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeClient:
    def __init__(self, text: str, fail: bool = False) -> None:
        self.text, self.fail = text, fail
        self.messages = self
        self.requests: list[dict] = []

    def with_options(self, **_kw):
        return self

    def create(self, **kw):
        self.requests.append(kw)
        if self.fail:
            raise analyzer.AnalysisError("hálózati hiba")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=10, output_tokens=10,
                                                     cache_creation_input_tokens=0, cache_read_input_tokens=0))


def with_client(fake, fn):
    orig = analyzer._client
    analyzer._client = lambda: fake
    try:
        return fn()
    finally:
        analyzer._client = orig


VIDEO = Tool("video:cut", "skill", "cut", "Cut and edit video clips with ffmpeg", CODE)
CFG = {"mode": "api", "recommend_auto_keywords": True, "vault_path": ""}


def test_request_and_result() -> None:
    print("Kérés és eredmény")
    fake = FakeClient(OUT)
    note = with_client(fake, lambda: analyzer.tool_keywords(VIDEO, CFG))
    req = fake.requests[-1]
    check("Haiku 5.5, low effort", req["model"] == "claude-haiku-5-5"
          and req.get("output_config", {}).get("effort") == "low", str(req.get("output_config")))
    user = json.dumps(req["messages"], ensure_ascii=False)
    check("a kérésben a leírás és az azonosító van", "ffmpeg" in user and "video:cut" in user)
    rows = [json.loads(line) for p in usage.USAGE_DIR.glob("*.jsonl") for line in p.read_text(encoding="utf-8").splitlines()]
    check("a költségnaplóban keywords típus", any(r["kind"] == "keywords" for r in rows), str(rows[-1:]))
    check("ToolNote generált jelöléssel", note.id == "video:cut" and note.source == "generált"
          and note.when_hu == "Videók vágásakor." and note.when_en == "When editing videos."
          and note.keywords[:2] == ["videó", "vágás"] and note.surfaces == CODE and note.kind == "skill", repr(note))


def test_missing_and_limit() -> None:
    print("Hiányzó elemek")
    tools = [Tool(f"x:{i}", "skill", str(i), "d", CODE) for i in range(25)]
    notes = {"x:0": vault.ToolNote(id="x:0")}
    miss = analyzer.missing_tools(tools, notes, limit=20)
    check("legfeljebb 20", len(miss) == 20, str(len(miss)))
    check("a jegyzetben szereplő kimarad", all(t.id != "x:0" for t in miss))


def test_fill_gate() -> None:
    print("Mikor fut (fill_tool_keywords)")
    vp = str(TMP / "vault")
    vault.ensure(vp)
    before = (vault.root(vp) / vault.TOOLS_NOTE).read_text(encoding="utf-8")
    orig = tools_catalog.cached
    tools_catalog.cached = lambda *a, **k: [VIDEO, Tool("anthropic-skills:docx", "skill", "docx", "Word", BOTH)]
    try:
        for name, cfg in (("kikapcsolva", {**CFG, "vault_path": vp, "recommend_auto_keywords": False}),
                          ("offline", {**CFG, "vault_path": vp, "mode": "offline"})):
            fake = FakeClient(OUT)
            n = with_client(fake, lambda: analyzer.fill_tool_keywords(cfg))
            check(f"{name}: nincs hívás", n == 0 and not fake.requests)
        fake = FakeClient(OUT, fail=True)
        n = with_client(fake, lambda: analyzer.fill_tool_keywords({**CFG, "vault_path": vp}))
        after = (vault.root(vp) / vault.TOOLS_NOTE).read_text(encoding="utf-8")
        check("hiba esetén nincs kivétel, a jegyzet változatlan", n == 0 and after == before)
        fake = FakeClient(OUT)
        n = with_client(fake, lambda: analyzer.fill_tool_keywords({**CFG, "vault_path": vp}))
        after = (vault.root(vp) / vault.TOOLS_NOTE).read_text(encoding="utf-8")
        notes = vault.load_tool_notes(vp)
        check("bekapcsolva csak az új elemre hív", n == 1 and len(fake.requests) == 1, f"{n} {len(fake.requests)}")
        check("bekerül generált jelöléssel", "video:cut" in notes and notes["video:cut"].source == "generált")
        check("a meglévő bejegyzések változatlanok", after.startswith(before))
        fake = FakeClient(OUT)
        n = with_client(fake, lambda: analyzer.fill_tool_keywords({**CFG, "vault_path": vp}))
        check("másodszorra már nincs hívás", n == 0 and not fake.requests)
    finally:
        tools_catalog.cached = orig


class SeqClient(FakeClient):
    """Hívásonként más válasz: az első rossz (levágott JSON), a többi jó."""

    def __init__(self, texts: list[str]) -> None:
        super().__init__(texts[0])
        self.texts = list(texts)

    def create(self, **kw):
        self.text = self.texts.pop(0) if self.texts else OUT
        return super().create(**kw)


def test_per_item_failure() -> None:
    print("Elemenkénti hiba")
    vp = str(TMP / "vault2")
    vault.ensure(vp)
    fake = FakeClient(OUT)
    with_client(fake, lambda: analyzer.tool_keywords(VIDEO, CFG))
    check("elég kimeneti keret (a Haiku 5.5 gondolkodása is ebbe számít)",
          fake.requests[-1]["max_tokens"] >= 1500, str(fake.requests[-1]["max_tokens"]))
    orig = tools_catalog.cached
    tools_catalog.cached = lambda *a, **k: [VIDEO, Tool("audio:mix", "skill", "mix", "Mix audio", CODE)]
    try:
        fake = SeqClient(['{"mikor": "levágott', OUT])
        n = with_client(fake, lambda: analyzer.fill_tool_keywords({**CFG, "vault_path": vp}))
        notes = vault.load_tool_notes(vp)
        check("egy elem hibája után a következő még sorra kerül", n == 1 and "audio:mix" in notes
              and "video:cut" not in notes, f"n={n}")
    finally:
        tools_catalog.cached = orig


def test_unreadable_note() -> None:
    print("Olvashatatlan jegyzet")
    vp = str(TMP / "vault3")
    vault.ensure(vp)
    p = vault.root(vp) / vault.TOOLS_NOTE
    p.write_text(p.read_text(encoding="utf-8"), encoding="utf-16")
    try:
        n = with_client(FakeClient(OUT), lambda: analyzer.fill_tool_keywords({**CFG, "vault_path": vp}))
        ok = n == 0
    except Exception as exc:  # noqa: BLE001
        ok = False
        print("   ", exc)
    check("nem UTF-8 jegyzet: nincs kivétel, nincs hívás", ok)


def test_setting() -> None:
    print("Beállítás")
    check("alapból ki", config.DEFAULTS.get("recommend_auto_keywords") is False)
    from PySide6.QtWidgets import QApplication
    import app
    QApplication.instance() or QApplication([])
    cfg = config.load()
    cfg.update({"vault_path": str(TMP / "vault"), "recommend_auto_keywords": False})
    started = []
    orig = app.start_tool_keywords
    app.start_tool_keywords = lambda c: started.append(c)
    try:
        dlg = app.SettingsDialog(cfg)
        check("a kapcsoló a mentett értéket mutatja", dlg.auto_keywords.currentData() is False)
        check("a súgó megemlíti a költséget", "0,001" in dlg.auto_keywords.toolTip()
              or "0.001" in dlg.auto_keywords.toolTip(), dlg.auto_keywords.toolTip())
        dlg.auto_keywords.setCurrentIndex(dlg.auto_keywords.findData(True))
        dlg._save()
        check("mentéskor frissül", config.load()["recommend_auto_keywords"] is True)
        check("bekapcsoláskor egyszer elindul", len(started) == 1)
    finally:
        app.start_tool_keywords = orig


def main() -> int:
    test_request_and_result()
    test_missing_and_limit()
    test_fill_gate()
    test_per_item_failure()
    test_unreadable_note()
    test_setting()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
