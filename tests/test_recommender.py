"""A skill-ajánló egyezése és a beillesztendő szöveg (recommender.py).

Futtatás:
    python tests/test_recommender.py

API és Qt nélkül; ideiglenes vault-mappával az alapjegyzethez.
Kilépési kód: 0 = minden ellenőrzés sikeres, 1 = volt hiba.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import i18n  # noqa: E402
import recommender as r  # noqa: E402
import vault  # noqa: E402
from tools_catalog import BOTH, CODE, Tool  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'HIBA'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def N(id, kws, kind="skill", surfaces=CODE, builtin=False, hu="Magyar mikor.", en="English when."):
    return vault.ToolNote(id=id, kind=kind, surfaces=surfaces, when_hu=hu, when_en=en,
                          keywords=kws, builtin=builtin)


TOOLS = [Tool("superpowers:brainstorming", "skill", "brainstorming", "Use before creative work", CODE),
         Tool("superpowers:writing-plans", "skill", "writing-plans", "Use when you have a spec", CODE),
         Tool("anthropic-skills:docx", "skill", "docx", "Word documents", BOTH)]
NOTES = {n.id: n for n in (
    N("superpowers:brainstorming", ["ötlet", "tervez", "új funkció", "idea", "design", "feature"]),
    N("superpowers:writing-plans", ["megvalósítási terv", "lépésenként", "implementation plan", "plan"]),
    N("anthropic-skills:docx", ["word", "docx", "word dokumentum", "dokumentum"], surfaces=BOTH),
    N("Explore", ["keresd meg", "hol van", "a projektben", "find"], kind="agent", builtin=True),
    N("nincs:telepitve", ["ötlet", "tervez", "új funkció"]),
)}
CANDS = r.candidates(TOOLS, NOTES)


def rid(prompt, surface="claude-code", skip=frozenset(), cands=None):
    rec = r.recommend(prompt, CANDS if cands is None else cands, surface, set(skip))
    return rec.id if rec else None


def test_surface_of() -> None:
    print("Felület")
    check("Claude Code", r.surface_of("Claude Code (VS Code)") == "claude-code")
    check("desktop és claude.ai", r.surface_of("Claude desktop") == r.surface_of("claude.ai") == "claude-ai")
    check("ismeretlen / üres", r.surface_of("") == r.surface_of("Jegyzettömb") == "")


def test_match_hu_en() -> None:
    print("Egyezés magyarul és angolul")
    check("magyar, ragozott alakok", rid("Szeretnék egy új funkciót tervezni, van egy ötletem")
          == "superpowers:brainstorming")
    check("angol", rid("I have an idea for a new feature, let's design it") == "superpowers:brainstorming")


def test_no_noise() -> None:
    print("Nincs zaj")
    for p in ("szia", "köszi, ez jó lett", "Írj egy e-mailt a kollégámnak a holnapi meetingről"):
        check(f"nincs ajánlás: {p!r}", rid(p) is None and rid(p, cands=DEFAULT) is None,
              f"{rid(p)} / {rid(p, cands=DEFAULT)}")


def test_skip_and_slash() -> None:
    print("Elvetés és meglévő parancs")
    p = "Szeretnék egy új funkciót tervezni, van egy ötletem"
    check("elvetett elem nem jön", rid(p, skip={"superpowers:brainstorming"}) != "superpowers:brainstorming")
    check("/-rel kezdődő prompt: nincs", rid("/superpowers:writing-plans " + p) is None)


def test_surface_filter() -> None:
    print("Felület szerinti szűrés")
    p = "Szeretnék egy új funkciót tervezni, van egy ötletem"
    check("claude.ai-on plugin-skill nem", rid(p, "claude-ai") is None)
    check("claude.ai-on szinkronizált skill igen",
          rid("Készíts egy Word dokumentumot a jelentésből", "claude-ai") == "anthropic-skills:docx")
    check("ismeretlen felület: nincs", rid(p, "") is None)
    check("beépített agent Claude Code-ban", rid("Keresd meg a projektben, hol van a beállítás betöltése")
          == "Explore")


def test_uninstalled_note_skipped() -> None:
    print("Nem telepített elem")
    only = r.candidates([], {"nincs:telepitve": NOTES["nincs:telepitve"]})
    check("jegyzetben van, de nincs felfedezve → soha",
          rid("Szeretnék egy új funkciót tervezni, van egy ötletem", cands=only) is None)


def test_default_note_examples() -> None:
    print("Az alapjegyzettel")
    for prompt, want in (
            ("Szeretnék egy új funkciót tervezni, van egy ötletem", {"superpowers:brainstorming"}),
            ("Hibát kell keresnem, a teszt elbukik", {"superpowers:systematic-debugging"}),
            ("Nézd át a kódot a merge előtt", {"code-review", "superpowers:requesting-code-review"}),
            ("Keresd meg a projektben, hol van a beállítás betöltése", {"Explore"})):
        got = rid(prompt, cands=DEFAULT)
        check(f"{prompt!r} → {sorted(want)}", got in want, str(got))


def test_insert_text() -> None:
    print("Beillesztendő szöveg")
    rec = r.recommend("Szeretnék egy új funkciót tervezni, van egy ötletem", CANDS, "claude-code", set())
    check("Claude Code, skill: /név az elejére",
          rec is not None and r.insert_text("terv X", rec, "claude-code", "hu") == "/superpowers:brainstorming terv X")
    ex = r.recommend("Keresd meg a projektben, hol van a beállítás betöltése", CANDS, "claude-code", set())
    check("Claude Code, agent, magyar (az + magánhangzó)", ex is not None and
          r.insert_text("Keresd meg X", ex, "claude-code", "hu") == "Használd az Explore agentet. Keresd meg X")
    check("Claude Code, agent, angol", ex is not None and
          r.insert_text("Find X", ex, "claude-code", "en") == "Use the Explore agent. Find X")
    dx = r.recommend("Készíts egy Word dokumentumot a jelentésből", CANDS, "claude-ai", set())
    check("claude.ai, magyar (a + mássalhangzó)", dx is not None and
          r.insert_text("Készíts X", dx, "claude-ai", "hu") == "Használd a docx skillt. Készíts X")
    check("claude.ai, angol", dx is not None and
          r.insert_text("Make X", dx, "claude-ai", "en") == "Use the docx skill. Make X")
    check("bizonytalan nyelv → angol", dx is not None and
          r.insert_text("X", dx, "claude-ai", "") == "Use the docx skill. X")


def test_label_and_why() -> None:
    print("Felirat és magyarázat")
    rec = r.recommend("Szeretnék egy új funkciót tervezni, van egy ötletem", CANDS, "claude-code", set())
    dx = r.recommend("Készíts egy Word dokumentumot a jelentésből", CANDS, "claude-ai", set())
    i18n.set_language("hu")
    check("Claude Code: /azonosító", rec is not None and rec.label == "/superpowers:brainstorming")
    check("magyar felületen a mikor", rec is not None and r.why(rec) == "Magyar mikor.")
    check("claude.ai: név + skill", dx is not None and dx.label == "docx skill")
    i18n.set_language("en")
    check("angol felületen a when", rec is not None and r.why(rec) == "English when.")
    i18n.set_language("hu")


def main() -> int:
    global DEFAULT
    tmp = Path(tempfile.mkdtemp(prefix="pb_rec_"))
    notes = vault.load_tool_notes(str(tmp))
    # a teszt kedvéért minden alapjegyzetbeli elem „telepített”
    DEFAULT = r.candidates([Tool(i, n.kind, i.split(":")[-1], "", n.surfaces) for i, n in notes.items()
                            if not n.builtin], notes)
    test_surface_of()
    test_match_hu_en()
    test_no_noise()
    test_skip_and_slash()
    test_surface_filter()
    test_uninstalled_note_skipped()
    test_default_note_examples()
    test_insert_text()
    test_label_and_why()
    print("\n" + ("MINDEN OK" if not FAILS else f"{len(FAILS)} HIBA: {FAILS}"))
    return 0 if not FAILS else 1


DEFAULT: list = []

if __name__ == "__main__":
    sys.exit(main())
