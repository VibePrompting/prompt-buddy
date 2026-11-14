"""Checks for multilinguality and predictive text (Hungarian + English).

Run:
    python tests/test_multilang.py          # offline checks (no API, free)
    python tests/test_multilang.py --api    # + real Claude calls (a few cents)

Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import analyzer  # noqa: E402
import config  # noqa: E402
import journal  # noqa: E402
import lang  # noqa: E402
import promptlog  # noqa: E402
import saved  # noqa: E402
import vault  # noqa: E402
from completer import PhraseModel  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def test_detect() -> None:
    print("Language detection")
    cases = [
        ("Írj egy rövid összefoglalót a projektről a csapatnak, felsorolásban.", "hu"),
        ("Write a short summary of the project for the team, as a bullet list.", "en"),
        ("Írj egy PowerShell scriptet, ami the latest files from the Downloads folder áthelyezi.", "mixed"),
        ("", ""), ("   \n ", ""),                              # empty input
        ("Szia", ""), ("Hi there", ""),                         # too short
        ("```python\nprint('hello world from the code')\n```", ""),   # code only
        ("🙂🙂 ### ​\x00 ---", ""),                         # unexpected characters
        ("Bitte schreibe eine kurze Zusammenfassung", ""),      # another language: no guess
        ("Explain `def összeg(a, b)` and why the function returns None", "en"),  # code skipped
    ]
    for text, want in cases:
        got = lang.detect(text)
        check(f"detect({text[:38]!r})", got == want, f"várt {want!r}, kapott {got!r}")
    check("instruction(en) asks for English", "in English" in lang.instruction("en"))
    check("instruction('') asks for the prompt's language", "own language" in lang.instruction(""))


def test_offline(vault_path: str) -> None:
    print("Offline analysis (question bank)")
    cfg = {**config.DEFAULTS, "mode": "offline", "vault_path": vault_path}
    bank = vault.load_bank(vault_path)
    en = analyzer.analyze("Write something about our project", bank, cfg)
    hu = analyzer.analyze("Írj valamit a projektünkről", bank, cfg)
    check("English prompt → English questions", bool(en["questions"]) and
          all(lang.detect(q["question"] + " " + " ".join(q["options"])) in ("en", "")
              and not any(c in q["question"] for c in "őűáé") for q in en["questions"]),
          "; ".join(q["question"] for q in en["questions"]))
    check("Hungarian prompt → Hungarian questions",
          bool(hu["questions"]) and any(c in "".join(q["question"] for q in hu["questions"])
                                        for c in "áéíóöőúüű"),
          "; ".join(q["question"] for q in hu["questions"]))
    full = analyzer.analyze("Write a short bullet list for the team about the project background", bank, cfg)
    check("English keywords in scoring", full["score"] > en["score"],
          f"{en['score']} → {full['score']}")
    check("empty prompt: no question, no crash",
          analyzer.questions("", bank, cfg) == {"questions": [], "filled": [], "covered": []})
    try:
        analyzer.score("   ", cfg, "", bank)
        check("scoring an empty prompt reports an error", False)
    except analyzer.AnalysisError:
        check("scoring an empty prompt reports an error", True)
    rw = analyzer.rewrite("Write a summary of the release for the team",
                          {"Who is the result for?": "management"}, cfg)
    check("offline rewrite extends in English", "Additional requirements:" in rw)
    # edge case: no language guess from 3 words → offline the (Hungarian) default header
    rw = analyzer.rewrite("Write a summary", {"Who?": "me"}, cfg)
    check("prompt too short: no guess (default header)", "További szempontok:" in rw)
    rw = analyzer.rewrite("Írj összefoglalót a csapatnak", {"Kinek szól?": "vezetőség"}, cfg)
    check("offline rewrite extends in Hungarian", "További szempontok:" in rw)


def test_phrase_model() -> None:
    print("Personal n-gram (predictive text)")
    m = PhraseModel()
    for _ in range(3):
        m.add_text("Kérlek, válaszolj magyarul és tömören.")
        m.add_text("Please answer in English and keep it short.")
        m.add_text("A szkriptek mappában vannak a régi fájlok.")
    for _ in range(2):
        m.add_text("Írj egy szkriptet, ami átmásolja a fájlokat.")
    cases = [
        ("Kérlek, vál", "aszolj magyarul és tömören."),
        # after finishing the word at most 4 words (MAX_PHRASE_WORDS)
        ("Please ans", "wer in English and keep"),
        ("Please answer ", "in English and keep"),          # at a word boundary: the certain continuation
        # the context picks the inflected form: "szkriptet" after "egy", "szkriptek" after "a"
        ("Kérlek írj egy szkr", "iptet, ami átmásolja a fájlokat"),
        ("Nézd meg a szkr", "iptek mappában vannak a régi"),
    ]
    for text, want in cases:
        got = m.predict(text)
        check(f"predict({text!r})", got == want, f"várt {want!r}, kapott {got!r}")
    for text in ("", "   ", "Hello.", "🙂🙂", "Valami teljesen ismeretlen szóv"):
        check(f"predict({text!r}) empty", m.predict(text) == "", repr(m.predict(text)))
    check("ALL CAPS continuation", m.predict("KÉRLEK, VÁL").startswith("ASZOLJ"), m.predict("KÉRLEK, VÁL"))


def test_storage(vault_path: str) -> None:
    print("Storage (saved prompt, vault log)")
    p = saved.save(vault_path, "Write a bullet list for the team about the release", 70)
    check("mentett prompt: nyelv: en", "nyelv: en" in p.read_text(encoding="utf-8"))
    p = saved.save(vault_path, "Írj egy felsorolást a csapatnak a kiadásról", None)
    check("mentett prompt: nyelv: hu", "nyelv: hu" in p.read_text(encoding="utf-8"))
    s = journal.new_session("offline")
    s.update({"action": "send", "final_text": "Write a summary for the team about the release",
              "lang": "en", "target": "Claude Code (VS Code)", "analyses": [],
              "answers": [], "rewrites": []})
    path = promptlog.append_session(vault_path, s, "", "Általános")
    text = path.read_text(encoding="utf-8") if path else ""
    check("vault log header: surface + EN", "Claude Code (VS Code)" in text and "· EN ·" in text)


def test_api() -> None:
    print("Real Claude calls (--api)")
    cfg = config.load()
    cfg["mode"] = "api"
    analyzer.warm_up()
    bank = vault.load_bank(cfg["vault_path"])
    for prompt, want in (("Write a report about our sales", "en"),
                         ("Írj egy jelentést az értékesítésről", "hu")):
        q = analyzer.questions(prompt, bank, cfg)
        qtext = " ".join(x["question"] + " " + " ".join(x["options"]) for x in q["questions"])
        check(f"language of the questions ({want})", lang.detect(qtext) == want, qtext[:90])
        rw = analyzer.rewrite(prompt, {}, cfg)
        check(f"language of the rewrite ({want})", lang.detect(rw) == want, rw[:90])
    fixes = analyzer.autofix("write me something about the projet for my boss", 2, cfg)
    ftext = " ".join(e["replace"] for e in fixes)
    check("fixes in English", not fixes or lang.detect(ftext) in ("en", ""), ftext[:90])


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    journal.LOG_DIR = tmp / "naplo"            # the real log is not touched
    vault_path = str(tmp / "vault")
    (tmp / "vault" / vault.HU.root).mkdir(parents=True)   # this test checks the Hungarian vault layout
    test_detect()
    test_offline(vault_path)
    test_phrase_model()
    test_storage(vault_path)
    if "--api" in sys.argv:
        test_api()
    print(f"\n{'ALL OK' if not FAILS else f'{len(FAILS)} FAILED: ' + ', '.join(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
