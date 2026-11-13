"""Többnyelvűség és prediktív szöveg ellenőrzése (magyar + angol).

Futtatás:
    python tests/test_multilang.py          # offline ellenőrzések (API nélkül, ingyenes)
    python tests/test_multilang.py --api    # + valódi Claude-hívások (néhány fillér)

Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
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
    print("Nyelvfelismerés")
    cases = [
        ("Írj egy rövid összefoglalót a projektről a csapatnak, felsorolásban.", "hu"),
        ("Write a short summary of the project for the team, as a bullet list.", "en"),
        ("Írj egy PowerShell scriptet, ami the latest files from the Downloads folder áthelyezi.", "mixed"),
        ("", ""), ("   \n ", ""),                              # üres bemenet
        ("Szia", ""), ("Hi there", ""),                         # túl rövid
        ("```python\nprint('hello world from the code')\n```", ""),   # csak kód
        ("🙂🙂 ### ​\x00 ---", ""),                         # váratlan karakterek
        ("Bitte schreibe eine kurze Zusammenfassung", ""),      # más nyelv: nem tippel
        ("Explain `def összeg(a, b)` and why the function returns None", "en"),  # kód kihagyva
    ]
    for text, want in cases:
        got = lang.detect(text)
        check(f"detect({text[:38]!r})", got == want, f"várt {want!r}, kapott {got!r}")
    check("instruction(en) angolt ír elő", "in English" in lang.instruction("en"))
    check("instruction('') a prompt nyelvét írja elő", "own language" in lang.instruction(""))


def test_offline(vault_path: str) -> None:
    print("Offline elemzés (Kérdésbank)")
    cfg = {**config.DEFAULTS, "mode": "offline", "vault_path": vault_path}
    bank = vault.load_bank(vault_path)
    en = analyzer.analyze("Write something about our project", bank, cfg)
    hu = analyzer.analyze("Írj valamit a projektünkről", bank, cfg)
    check("angol prompt → angol kérdések", bool(en["questions"]) and
          all(lang.detect(q["question"] + " " + " ".join(q["options"])) in ("en", "")
              and not any(c in q["question"] for c in "őűáé") for q in en["questions"]),
          "; ".join(q["question"] for q in en["questions"]))
    check("magyar prompt → magyar kérdések",
          bool(hu["questions"]) and any(c in "".join(q["question"] for q in hu["questions"])
                                        for c in "áéíóöőúüű"),
          "; ".join(q["question"] for q in hu["questions"]))
    full = analyzer.analyze("Write a short bullet list for the team about the project background", bank, cfg)
    check("angol kulcsszavak a pontozásban", full["score"] > en["score"],
          f"{en['score']} → {full['score']}")
    check("üres prompt: nincs kérdés, nem száll el",
          analyzer.questions("", bank, cfg) == {"questions": [], "filled": [], "covered": []})
    try:
        analyzer.score("   ", cfg, "", bank)
        check("üres prompt pontozása hibát jelez", False)
    except analyzer.AnalysisError:
        check("üres prompt pontozása hibát jelez", True)
    rw = analyzer.rewrite("Write a summary of the release for the team",
                          {"Who is the result for?": "management"}, cfg)
    check("offline átírás angolul bővít", "Additional requirements:" in rw)
    # határeset: 3 szóból nem tippel nyelvet → offline a (magyar) alapértelmezett fejléc
    rw = analyzer.rewrite("Write a summary", {"Who?": "me"}, cfg)
    check("túl rövid prompt: nincs tippelés (alapértelmezett fejléc)", "További szempontok:" in rw)
    rw = analyzer.rewrite("Írj összefoglalót a csapatnak", {"Kinek szól?": "vezetőség"}, cfg)
    check("offline átírás magyarul bővít", "További szempontok:" in rw)


def test_phrase_model() -> None:
    print("Személyes n-gram (prediktív szöveg)")
    m = PhraseModel()
    for _ in range(3):
        m.add_text("Kérlek, válaszolj magyarul és tömören.")
        m.add_text("Please answer in English and keep it short.")
        m.add_text("A szkriptek mappában vannak a régi fájlok.")
    for _ in range(2):
        m.add_text("Írj egy szkriptet, ami átmásolja a fájlokat.")
    cases = [
        ("Kérlek, vál", "aszolj magyarul és tömören."),
        # a szó befejezése után legfeljebb 4 szó (MAX_PHRASE_WORDS)
        ("Please ans", "wer in English and keep"),
        ("Please answer ", "in English and keep"),          # szóhatáron: biztos folytatás
        # a környezet választja a ragozott alakot: "egy" után "szkriptet", "a" után "szkriptek"
        ("Kérlek írj egy szkr", "iptet, ami átmásolja a fájlokat"),
        ("Nézd meg a szkr", "iptek mappában vannak a régi"),
    ]
    for text, want in cases:
        got = m.predict(text)
        check(f"predict({text!r})", got == want, f"várt {want!r}, kapott {got!r}")
    for text in ("", "   ", "Hello.", "🙂🙂", "Valami teljesen ismeretlen szóv"):
        check(f"predict({text!r}) üres", m.predict(text) == "", repr(m.predict(text)))
    check("CSUPA NAGY folytatás", m.predict("KÉRLEK, VÁL").startswith("ASZOLJ"), m.predict("KÉRLEK, VÁL"))


def test_storage(vault_path: str) -> None:
    print("Tárolás (mentett prompt, vault-napló)")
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
    check("vault-napló fejléc: felület + EN", "Claude Code (VS Code)" in text and "· EN ·" in text)


def test_api() -> None:
    print("Valódi Claude-hívások (--api)")
    cfg = config.load()
    cfg["mode"] = "api"
    analyzer.warm_up()
    bank = vault.load_bank(cfg["vault_path"])
    for prompt, want in (("Write a report about our sales", "en"),
                         ("Írj egy jelentést az értékesítésről", "hu")):
        q = analyzer.questions(prompt, bank, cfg)
        qtext = " ".join(x["question"] + " " + " ".join(x["options"]) for x in q["questions"])
        check(f"kérdések nyelve ({want})", lang.detect(qtext) == want, qtext[:90])
        rw = analyzer.rewrite(prompt, {}, cfg)
        check(f"átírás nyelve ({want})", lang.detect(rw) == want, rw[:90])
    fixes = analyzer.autofix("write me something about the projet for my boss", 2, cfg)
    ftext = " ".join(e["replace"] for e in fixes)
    check("javítások angolul", not fixes or lang.detect(ftext) in ("en", ""), ftext[:90])


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    journal.LOG_DIR = tmp / "naplo"            # a valódi naplót nem érinti
    vault_path = str(tmp / "vault")
    (tmp / "vault" / vault.HU.root).mkdir(parents=True)   # ez a teszt a magyar vault-elrendezést nézi
    test_detect()
    test_offline(vault_path)
    test_phrase_model()
    test_storage(vault_path)
    if "--api" in sys.argv:
        test_api()
    print(f"\n{'MINDEN OK' if not FAILS else f'{len(FAILS)} HIBA: ' + ', '.join(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
