"""Vault layout: Hungarian or English folder/note names, detected from what exists.

Run:
    python tests/test_vault_layout.py

No API calls; temporary settings and vault folders.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_layout_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import journal  # noqa: E402
import modes  # noqa: E402
import promptlog  # noqa: E402
import saved  # noqa: E402
import vault  # noqa: E402
import weekly  # noqa: E402

journal.LOG_DIR = TMP / "naplo"
FAILS: list[str] = []
HU_ROOT, EN_ROOT = "50 Prompt Buddy", "Prompt Buddy"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def set_ui(lang: str) -> None:
    config.save({**config.load(), "ui_lang": lang})
    vault.clear_layout_cache()


_n = 0


def new_vault(*dirs: str, files: tuple[str, ...] = ()) -> Path:
    global _n
    _n += 1
    p = TMP / f"v{_n}"
    p.mkdir()
    for d in dirs:
        (p / d).mkdir()
    for f in files:
        (p / f).write_text("x", encoding="utf-8")
    return p


def roots(p: Path) -> tuple[bool, bool]:
    return (p / HU_ROOT).is_dir(), (p / EN_ROOT).is_dir()


def test_resolution() -> None:
    print("Resolution")
    set_ui("en")
    p = new_vault()
    vault.ensure(str(p))
    check("empty vault + ui_lang en -> English root created", roots(p) == (False, True), str(roots(p)))
    check("layout says en", vault.layout(str(p)).lang == "en")
    set_ui("hu")
    p = new_vault()
    vault.ensure(str(p))
    check("empty vault + ui_lang hu -> Hungarian root", roots(p) == (True, False), str(roots(p)))
    set_ui("en")
    p = new_vault(HU_ROOT)
    vault.ensure(str(p))
    check("existing Hungarian vault with ui_lang en stays Hungarian",
          roots(p) == (True, False) and vault.layout(str(p)).lang == "hu", str(roots(p)))
    p = new_vault(HU_ROOT, EN_ROOT)
    check("both roots -> Hungarian", vault.layout(str(p)).lang == "hu")
    set_ui("hu")
    p = new_vault(files=(EN_ROOT,))
    vault.ensure(str(p))
    check("a FILE named 'Prompt Buddy' does not count",
          vault.layout(str(p)).lang == "hu" and (p / EN_ROOT).is_file(), str(roots(p)))
    set_ui("en")
    a, b = new_vault(HU_ROOT), new_vault()
    check("two vault paths resolve independently",
          vault.layout(str(a)).lang == "hu" and vault.layout(str(b)).lang == "en")


def test_folders() -> None:
    print("Folders")
    set_ui("en")
    p = new_vault()
    ctx = vault.load_context(str(p), "Proj")
    check("context header is English", ctx.startswith("### Active Claude project"), ctx[:40])
    base = p / EN_ROOT
    check("saved prompts under 'Saved prompts'", saved.folder(str(p)) == base / "Saved prompts", str(saved.folder(str(p))))
    check("weekly under 'Weekly summary'", weekly.week_path(str(p), dt.date(2026, 11, 2)).parent == base / "Weekly summary")
    check("modes under 'Modes'", modes.ensure(str(p)) == base / "Modes")
    s = {"id": "s1", "type": "session", "action": "send", "final_text": "Write a summary of the report",
         "analyses": [], "edits": [], "answers": [], "rewrites": []}
    path = promptlog.append_session(str(p), s, "", "General")
    check("daily log under 'Prompt log'", path is not None and path.parent == base / "Prompt log", str(path))
    check("context and projects under 'Context/Projects'", (base / "Context" / "Projects").is_dir())


HU_LETTERS = set("áéíóöőúüűÁÉÍÓÖŐÚÜŰ")


def hungarian(text: str) -> str:
    return "".join(sorted({c for c in text if c in HU_LETTERS}))


def test_starter_content() -> None:
    print("Starter content")
    set_ui("en")
    p = new_vault()
    vault.ensure(str(p))
    base = p / EN_ROOT
    for rel in ("Context/About me.md", "Context/About Prompt Buddy.md"):
        txt = (base / rel).read_text(encoding="utf-8")
        check(f"English vault: {rel} is English", not hungarian(txt), hungarian(txt))
    bank_txt = (base / "Question bank.md").read_text(encoding="utf-8")
    no_kw = "\n".join(ln for ln in bank_txt.splitlines() if not ln.lstrip().startswith("- keywords:"))
    check("English vault: question bank is English (keywords may be bilingual)", not hungarian(no_kw),
          hungarian(no_kw))
    bank = vault.load_bank(str(p))
    check("English bank parses and keeps the 5 ids",
          [i.id for i in bank] == ["cel", "kozonseg", "formatum", "terjedelem", "hatter"]
          and all(i.question and i.options and i.keywords for i in bank), str([i.id for i in bank]))
    check("English bank keywords include Hungarian ones", any("készíts" in i.keywords for i in bank))
    (base / "Question bank.md").write_text(
        "## x\n- kérdés: Mi?\n- mikor: mindig\n- opciók: a; b\n- kulcsszavak: k\n", encoding="utf-8")
    check("bank with Hungarian keys in an English vault parses",
          [(i.question, i.options) for i in vault.load_bank(str(p))] == [("Mi?", ["a", "b"])])
    set_ui("hu")
    h = new_vault()
    (vault.root(str(h)) / "Kérdésbank.md").parent.mkdir(parents=True, exist_ok=True)
    (vault.root(str(h)) / "Kérdésbank.md").write_text(
        "## x\n- question: What?\n- when: always\n- options: a; b\n- keywords: k\n", encoding="utf-8")
    check("bank with English keys in a Hungarian vault parses",
          [(i.question, i.options) for i in vault.load_bank(str(h))] == [("What?", ["a", "b"])])
    set_ui("en")
    ms = {m.id: m for m in modes.load(str(p))}
    ids = ["altalanos", "kodolas", "iskola", "uzleti", "elemzes", "dokumentacio", "marketing", "loop"]
    check("English modes load with the same ids", list(ms) == ids, str(list(ms)))
    check("English modes have methods", all(ms[i].methods for i in ids[1:]),
          str([i for i in ids[1:] if not ms[i].methods]))
    mode_txt = "".join(f.read_text(encoding="utf-8") for f in (base / "Modes").glob("*.md"))
    check("English mode notes are English", not hungarian(mode_txt), hungarian(mode_txt))
    check("English mode note uses mode_id", "mode_id: kodolas" in mode_txt)
    card = vault.create_project_card(str(p), "Proj")
    check("English project card is English", not hungarian(card.read_text(encoding="utf-8")))
    card.write_text("---\npb_mode: elemzes\n---\n# Proj\n", encoding="utf-8")
    check("pb_mode read", modes.project_mode(str(p), "Proj") == "elemzes")
    card.write_text("---\npb_mod: iskola\n---\n# Proj\n", encoding="utf-8")
    check("pb_mod still read", modes.project_mode(str(p), "Proj") == "iskola")
    for lang_, lay in (("hu", vault.HU), ("en", vault.EN)):
        set_ui(lang_)
        v = new_vault()
        vault.ensure(str(v))
        txt = (vault.root(str(v)) / lay.context / lay.about_pb).read_text(encoding="utf-8").lower()
        check(f"about-PB card is neutral ({lang_})", "fejleszti" not in txt and "develop" not in txt, txt[:120])


def test_cross_language() -> None:
    print("Prompt / UI language differs from the vault language")
    import analyzer
    import i18n
    set_ui("en")
    p = new_vault()
    bank = vault.load_bank(str(p))
    qs = analyzer.questions("Készíts egy rövid összefoglalót a jelentésről", bank,
                            {"mode": "offline"}, [], "", "", "hu")["questions"]
    check("English vault + Hungarian prompt offline: Hungarian questions",
          qs and all(hungarian(q["question"]) for q in qs), str([q["question"] for q in qs]))
    h = new_vault(HU_ROOT)
    (vault.root(str(h)) / "Kérdésbank.md").write_text(
        "## cel\n- kérdés: Saját kérdés?\n- opciók: a; b\n- kulcsszavak: zzz\n", encoding="utf-8")
    qs = analyzer.questions("Készíts egy rövid összefoglalót", vault.load_bank(str(h)),
                            {"mode": "offline"}, [], "", "", "hu")["questions"]
    check("Hungarian vault: the user's own Hungarian question is kept", [q["question"] for q in qs] == ["Saját kérdés?"],
          str([q["question"] for q in qs]))
    ms = {m.id: m for m in modes.load(str(p))}
    try:
        i18n.set_language("hu")
        check("Hungarian UI shows Hungarian names for built-in modes in an English vault",
              i18n.mode_title("kodolas", ms["kodolas"].title) == "Kódolás és automatizálás",
              i18n.mode_title("kodolas", ms["kodolas"].title))
        check("custom mode keeps its note name", i18n.mode_title("sajat", "Saját mód") == "Saját mód")
    finally:
        i18n.set_language("en")


def test_skill_note() -> None:
    print("Skill note")
    import tools_default
    set_ui("en")
    e = new_vault()
    vault.ensure(str(e))
    set_ui("hu")
    h = new_vault()
    vault.ensure(str(h))
    en_txt = (vault.root(str(e)) / vault.EN.tools).read_text(encoding="utf-8")
    check("English skill note uses English keys",
          "- type:" in en_txt and "- surface:" in en_txt and "- keywords:" in en_txt
          and "- típus:" not in en_txt and "- felület:" not in en_txt and "- forrás:" not in en_txt)
    check("English skill note keeps both mikor and when", "- mikor:" in en_txt and "- when:" in en_txt)
    intro = en_txt.split("\n## ", 1)[0]
    check("English skill note intro is English", not hungarian(intro), hungarian(intro))
    check("skill note intro names Ctrl+Space (both languages)",
          "Ctrl+Space" in intro and "Ctrl+Space" in tools_default.default_tools_note("hu").split("\n## ", 1)[0])
    en_notes, hu_notes = vault.load_tool_notes(str(e)), vault.load_tool_notes(str(h))
    check("English note parses to the same ToolNote values as the Hungarian",
          en_notes == hu_notes, str(set(en_notes) ^ set(hu_notes)))
    vault.append_tool_notes(str(e), [vault.ToolNote(id="x:new", kind="skill", when_hu="Mindig.",
                                                    when_en="Always.", keywords=["a", "b"], source="generált")])
    tail = (vault.root(str(e)) / vault.EN.tools).read_text(encoding="utf-8").split("## x:new", 1)[1]
    check("appending in an English vault uses English keys",
          "- type: skill" in tail and "- source: generated" in tail and "- forrás" not in tail, tail)
    check("appended entry reads back as generált", vault.load_tool_notes(str(e))["x:new"].source == "generált")
    (vault.root(str(e)) / vault.EN.tools).write_text(
        "## y:old\n- típus: command\n- felület: mind\n- beépített: igen\n- kulcsszavak: k\n- forrás: kézi\n",
        encoding="utf-8")
    n = vault.load_tool_notes(str(e))["y:old"]
    check("Hungarian keys in an English vault still parse",
          n.kind == "command" and n.builtin and n.surfaces == frozenset({"claude-code", "claude-ai"}))


SESSION = {"id": "s9", "type": "session", "action": "send", "target": "Claude desktop", "lang": "hu",
           "final_text": "Írj egy rövid összefoglalót", "final_score": 70, "final_scores": {"cel": 80},
           "analyses": [{"text": "Írj egy összefoglalót", "score": 40, "scores": {"cel": 50}, "questions": []}],
           "edits": [{"category": "konkretsag", "status": "elfogadva"}],
           "answers": [], "rewrites": [{"text": "Írj…", "accepted": False, "score_after": 60}]}


def without_prompts(text: str) -> str:
    """The note text without the quoted prompt lines (those stay in the prompt's own language)."""
    return "\n".join(ln for ln in text.splitlines() if not ln.startswith(">") and "→" not in ln)


def test_generated_notes() -> None:
    print("Generated notes follow the vault language")
    import i18n
    set_ui("en")
    e = new_vault()
    vault.ensure(str(e))
    i18n.set_language("hu")
    try:
        path = promptlog.append_session(str(e), dict(SESSION), "", modes.load(str(e))[0].title)
        promptlog.append_rewrite(str(e), "s9", "Írj egy összefoglalót", {"text": "Írj…", "score_after": 60},
                                 {"score": 40}, {}, "General")
        promptlog.append_feedback(str(e), "s9", "jo")
        raw = path.read_text(encoding="utf-8")
        txt = without_prompts(raw)
        check("English vault + Hungarian UI: daily log is English", not hungarian(txt), hungarian(txt))
        check("English log has 'Score:' and the general mode as 'General'", "- Score:" in raw and "General" in raw,
              raw[-400:])
        check("feedback label in English", "Good answer" in txt)
        journal.LOG_DIR.mkdir(parents=True, exist_ok=True)
        (journal.LOG_DIR / "2026-11.jsonl").write_text(json.dumps(
            {**SESSION, "started": "2026-11-03T10:00:00", "ended": "2026-11-03T10:05:00"}) + "\n",
            encoding="utf-8")
        wk = weekly.write(str(e), dt.date(2026, 11, 4)).read_text(encoding="utf-8")
        check("English vault: weekly summary is English", "## In short" in wk and not hungarian(wk), hungarian(wk))
        sp = saved.save(str(e), "Write a short summary of the report", 72).read_text(encoding="utf-8")
        check("English vault: saved prompt frontmatter English",
              "type: prompt" in sp and "score: 72" in sp and "language: en" in sp and "tipus" not in sp, sp[:200])
        set_ui("hu")
        h = new_vault()
        vault.ensure(str(h))
        hp = promptlog.append_session(str(h), dict(SESSION), "", "Általános")
        promptlog.append_feedback(str(h), "s9", "jo")
        ht = hp.read_text(encoding="utf-8")
        check("Hungarian vault: daily log unchanged", "Pontszám:" in ht and "Jó válasz" in ht, ht[-300:])
        hs = saved.save(str(h), "Írj egy rövid összefoglalót", 50).read_text(encoding="utf-8")
        check("Hungarian vault: saved prompt frontmatter unchanged", "tipus: prompt" in hs and "pontszam: 50" in hs)
    finally:
        i18n.set_language("en")
    from learner import Learner, Stat
    ln = Learner()
    ln.edits = {"helyesiras": Stat(accepted=0.5, rejected=9)}
    ln.questions = {"kozonseg": Stat(accepted=0.2, rejected=8)}
    pref = ln.preference_text()
    check("learned habits for the model are English", pref.startswith("### Learned habits")
          and not hungarian(pref.replace("helyesírás", "")), pref)


def test_settings_names() -> None:
    print("Settings name the real vault folders")
    from PySide6.QtWidgets import QApplication
    import app
    import i18n
    QApplication.instance() or QApplication([])
    set_ui("en")
    e, h = new_vault(), new_vault(HU_ROOT)
    for v, log, tools, saved_dir, name in ((e, "Prompt log", "Skill suggestions", "Saved prompts", "English"),
                                           (h, "Prompt-napló", "Skill-ajánló", "Mentett promptok", "Hungarian")):
        cfg = {**config.load(), "vault_path": str(v)}
        dlg = app.SettingsDialog(cfg)
        texts = " ".join([dlg.vault_log.itemText(i) for i in range(dlg.vault_log.count())]
                         + [dlg.recommend.toolTip(), dlg.auto_keywords.toolTip()])
        check(f"{name} vault: settings name '{log}' and '{tools}'", log in texts and tools in texts, texts[:300])
        tip = i18n.t("save_tip", **vault.ui_names(str(v)))
        check(f"{name} vault: save tooltip names '{saved_dir}'", saved_dir in tip, tip)
        dlg.close()
    check("language tooltip no longer says the vault log stays Hungarian",
          "stays Hungarian" not in i18n.t("ui_lang_tip"), i18n.t("ui_lang_tip"))


def tree(p: Path) -> list[str]:
    return sorted(str(x.relative_to(p)) + ("/" if x.is_dir() else f" {x.stat().st_size}") for x in p.rglob("*"))


def test_review_fixes() -> None:
    print("Final review fixes")
    set_ui("en")
    p = new_vault()
    check("neither root yet -> English for now", vault.layout(str(p)).lang == "en")
    (p / HU_ROOT).mkdir()
    check("the Hungarian root appearing later is picked up (no stale cache)", vault.layout(str(p)).lang == "hu")
    vault.ensure(str(p))
    check("and no English root is created next to it", roots(p) == (True, False), str(roots(p)))

    p = new_vault(HU_ROOT, EN_ROOT)
    (p / EN_ROOT / "Kérdésbank.md").write_text("## régi\n- kérdés: Régi?\n", encoding="utf-8")
    (p / EN_ROOT / "Mentett promptok").mkdir()
    (p / EN_ROOT / "Mentett promptok" / "régi.md").write_text("régi", encoding="utf-8")
    before = tree(p / EN_ROOT)
    v = str(p)
    vault.ensure(v)
    modes.ensure(v)
    vault.load_bank(v)
    vault.load_tool_notes(v)
    vault.append_tool_notes(v, [vault.ToolNote(id="x:y", when_hu="M.", when_en="W.", keywords=["k"])])
    vault.create_project_card(v, "Proj")
    vault.load_context(v, "Proj")
    saved.save(v, "Írj egy összefoglalót a jelentésről", 60)
    promptlog.append_session(v, dict(SESSION), "", "Általános")
    promptlog.append_feedback(v, "s9", "jo")
    weekly.write(v, dt.date(2026, 11, 4))
    check("both roots: every write goes to the Hungarian folder, the old English folder is untouched",
          tree(p / EN_ROOT) == before and sorted(x.name for x in p.iterdir()) == [HU_ROOT, EN_ROOT],
          str(sorted(x.name for x in p.iterdir())))
    wk = weekly.write(v, dt.date(2026, 11, 4)).read_text(encoding="utf-8")
    check("Hungarian weekly closing note is one quoted line",
          "felajánlja, hogy észrevegye" in wk and not any(ln.startswith(" hogy") for ln in wk.splitlines()),
          wk[-300:])
    set_ui("en")
    e = new_vault()
    wke = weekly.write(str(e), dt.date(2026, 11, 4)).read_text(encoding="utf-8")
    check("English weekly closing note is one quoted line", "now and then, so it notices" in wke, wke[-300:])


def main() -> int:
    test_review_fixes()
    test_settings_names()
    test_resolution()
    test_folders()
    test_starter_content()
    test_cross_language()
    test_skill_note()
    test_generated_notes()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
