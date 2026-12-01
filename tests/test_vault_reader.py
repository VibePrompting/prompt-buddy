"""Reading the user's vault for context: index, ranking, excerpts (allowed folders only).

Run:
    python tests/test_vault_reader.py

A synthetic vault in a temporary folder; the user's real vault is never touched. No Qt, no API.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vault_reader as vr  # noqa: E402

FAILS: list[str] = []
V = Path(tempfile.mkdtemp(prefix="pb_vault_reader_"))
ALLOWED = ["10 Webshop", "40 Pénzügyek", "50 Prompt Buddy"]

MOC = """---
tags:
  - webshop
  - lc
aliases:
  - árajánlat
status: folyamatban
---
# Projekt — MOC

Bevezető szöveg a webshopról.

## Döntésnapló
- 2026-10-01 Az LC-sablon Word alapú marad.

## Nyitott kérdések
- Ki hagyja jóvá a sablont?

## Egyéb
Ez a rész nem kell a kivágatba.
"""


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def write(rel: str, text: str | bytes) -> Path:
    p = V / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        p.write_bytes(text)
    else:
        p.write_text(text, encoding="utf-8")
    return p


def build() -> None:
    write("10 Webshop/Projekt — MOC.md", MOC)
    write("10 Webshop/Sablon útmutató.md", "# Sablon útmutató\n\nÁltalános sablon leírás.\n")
    write("40 Pénzügyek/41 Iktatás/Számla iktatás.md",
          "# Számla iktatás\n\nA beérkező számlák iktatása kézzel történik.\n\nMás bekezdés.\n")
    write("40 Pénzügyek/Sablon útmutató.md", "# Sablon útmutató\n\nMásik sablon.\n")
    write("70 Privát/Titok.md", "# Titok\n\nszámlák árajánlat sablon iktatás\n")
    write("50 Prompt Buddy/Prompt Buddy.md", "# Prompt Buddy\n\n## Döntésnapló\n- A döntés.\n")
    write("50 Prompt Buddy/Kontextus/Rólam.md", "# Rólam\n\nszámlák iktatás\n")
    write("50 Prompt Buddy/Prompt-napló/x.md", "# x\n\nszámlák iktatás\n")
    write("50 Prompt Buddy/Mentett promptok/y.md", "# y\n\nszámlák iktatás\n")


def titles(notes) -> list[str]:
    return [n.title for n in notes]


def test_index() -> None:
    print("Index: allowed folders only")
    idx = vr.Index(str(V), ALLOWED)
    found = {str(n.path.relative_to(V)).replace("\\", "/") for n in idx.notes()}
    check("a folder that is not allowed is never listed", not any(f.startswith("70 ") for f in found), str(found))
    check("Prompt Buddy's own folders are never listed",
          not any(s in f for f in found for s in ("Kontextus", "Prompt-napló", "Mentett promptok")), str(found))
    check("Prompt Buddy's other notes are listed", "50 Prompt Buddy/Prompt Buddy.md" in found)
    check("subfolders are searched", "40 Pénzügyek/41 Iktatás/Számla iktatás.md" in found)
    moc = next(n for n in idx.notes() if n.title == "Projekt — MOC")
    check("frontmatter: tags and aliases", moc.tags == ("webshop", "lc") and moc.aliases == ("árajánlat",),
          f"{moc.tags} {moc.aliases}")
    check("headings", "Döntésnapló" in moc.headings, str(moc.headings))
    check("no folders, no notes", vr.Index(str(V), []).notes() == [])
    check("a missing folder is ignored", vr.Index(str(V), ["99 Nincs"]).notes() == [])
    check("readable folders: the top-level folders",
          vr.readable_folders(str(V)) == ["10 Webshop", "40 Pénzügyek", "50 Prompt Buddy", "70 Privát"],
          str(vr.readable_folders(str(V))))


def test_rank() -> None:
    print("Ranking")
    notes = vr.Index(str(V), ALLOWED).notes()
    r = vr.rank(notes, "a számlák iktatását automatizálnám")
    check("Hungarian suffixes: the invoice note first", r and r[0][1].title == "Számla iktatás",
          str([(round(s, 1), n.title) for s, n in r[:3]]))
    r = vr.rank(notes, "árajánlat sablon")
    check("an alias finds the MOC", r and r[0][1].title == "Projekt — MOC", str([n.title for _, n in r[:3]]))
    r = vr.rank(notes, "sablon útmutató", project="Webshop")
    check("the active project wins a tie", r and r[0][1].folder == "10 Webshop", str([(n.folder, n.title) for _, n in r[:3]]))
    check("only stop words or short words: nothing", vr.rank(notes, "ok mehet") == [])


def test_excerpt() -> None:
    print("Excerpts")
    idx = vr.Index(str(V), ALLOWED)
    moc = next(n for n in idx.notes() if n.title == "Projekt — MOC")
    ex = vr.excerpt(moc, "árajánlat", 800)
    check("decisions and open questions are cut out", "Word alapú" in ex and "hagyja jóvá" in ex, ex)
    check("other sections are left out", "nem kell a kivágatba" not in ex, ex)
    inv = next(n for n in idx.notes() if n.title == "Számla iktatás")
    ex = vr.excerpt(inv, "számlák iktatása", 800)
    check("no decision section: the paragraphs with the prompt's words", "kézzel" in ex and "Más bekezdés" not in ex, ex)
    block = vr.context_block([moc, inv], "árajánlat számla")
    check("the block is capped", 0 < len(block) <= vr.BLOCK_CHARS, str(len(block)))
    check("the block is stable", block == vr.context_block([moc, inv], "árajánlat számla"))
    check("no notes, no block", vr.context_block([], "x") == "")


def test_faults() -> None:
    print("Faults")
    write("10 Webshop/Rossz fejléc.md", "---\ntags: [a, b\naliases:\n\t- x\n# Rossz fejléc\n\nszöveg\n")
    write("10 Webshop/Latin.md", "# Latin\n\nsz\xe1mla".encode("latin-1"))
    try:
        notes = vr.Index(str(V), ALLOWED).notes()
        ok = True
    except Exception as exc:          # noqa: BLE001
        ok, notes = False, []
        print("   ", exc)
    check("broken frontmatter and non-UTF-8 files do not crash", ok)
    check("broken frontmatter: indexed by title", "Rossz fejléc" in titles(notes), str(titles(notes)))

    gone = write("10 Webshop/Eltűnő.md", "# Eltűnő\n\n## Döntésnapló\n- d\n")
    idx = vr.Index(str(V), ALLOWED)
    note = next(n for n in idx.notes() if n.title == "Eltűnő")
    gone.unlink()
    check("a deleted note gives an empty excerpt", vr.excerpt(note, "d", 500) == "")
    check("a deleted note leaves the index", "Eltűnő" not in titles(idx.notes(force=True)))

    p = write("10 Webshop/Változó.md", "---\ntags:\n  - regi\n---\n# Változó\n")
    idx = vr.Index(str(V), ALLOWED)
    idx.notes()
    p.write_text("---\ntags:\n  - uj\n---\n# Változó\n", encoding="utf-8")
    later = time.time() + 5
    os.utime(p, (later, later))
    note = next(n for n in idx.notes(force=True) if n.title == "Változó")
    check("a changed note is read again", note.tags == ("uj",), str(note.tags))

    real = vr._cloud_only
    vr._cloud_only = lambda path, attrs=0: Path(path).name == "Sablon útmutató.md"
    try:
        check("a cloud-only note is skipped",
              "Sablon útmutató" not in titles(vr.Index(str(V), ALLOWED).notes()))
    finally:
        vr._cloud_only = real


def test_review_fixes() -> None:
    """Final review: nothing outside the allowed folders, whatever the folder value or the links."""
    print("Review fixes")
    drive = V.drive or "C:"
    for bad in (drive, drive.lower(), str(V), "..", "10 Webshop/..", str(V / "70 Privát"), "70 Privát\\..\\70 Privát"):
        got = titles(vr.Index(str(V), [bad]).notes())
        check(f"the folder value {bad!r} reads nothing", got == [], str(got[:3]))

    import _winapi
    link = V / "10 Webshop" / "link"
    loop = V / "10 Webshop" / "loop"
    own = V / "10 Webshop" / "pbown"
    try:
        _winapi.CreateJunction(str(V / "70 Privát"), str(link))
        _winapi.CreateJunction(str(V / "10 Webshop"), str(loop))
        _winapi.CreateJunction(str(V / "50 Prompt Buddy" / "Kontextus"), str(own))
        got = titles(vr.Index(str(V), ["10 Webshop"]).notes(force=True))
        check("a junction to a folder that is not allowed is not followed", "Titok" not in got, str(got))
        check("a junction to Prompt Buddy's own folder is not followed", "Rólam" not in got, str(got))
        check("a looping junction does not repeat notes", len(got) == len(set(got)), str(len(got)))
    finally:
        for j in (link, loop, own):
            if j.exists() or j.is_junction():
                os.rmdir(j)

    inv = next(n for n in vr.Index(str(V), ALLOWED).notes() if n.title == "Számla iktatás")
    picker = vr.Picker()
    idx = vr.Index(str(V), ALLOWED)
    picker.pick(idx, "a számlák iktatását automatizálnám")
    check("the picker chose the invoice note", inv.path in {n.path for n in picker.current})
    got = picker.pick(idx, "írj egy python osztályt az időjárás lekérdezéséhez")
    check("an unrelated prompt drops the old notes", got == [] and picker.current == [], str(titles(got)))

    for value in (5, "10 Webshop", None, [5, None], {"a": 1}):
        cfg = {"mode": "api", "vault_path": str(V), "vault_read_folders": value}
        try:
            block, notes = vr.block_for(cfg, "számlák iktatása")
            ok = True
        except Exception as exc:          # noqa: BLE001
            ok, block, notes = False, "", []
            print("   ", type(exc).__name__, exc)
        check(f"a wrong folder value {value!r} does not crash and reads nothing", ok and block == "" and notes == [])
    check("a single folder name as text is not split into letters",
          vr.folders_of({"vault_read_folders": "10 Webshop"}) == [])


def test_speed() -> None:
    print("Speed")
    for i in range(1000):
        write(f"80 Sok/{i // 100}/Jegyzet {i}.md", f"---\ntags:\n  - t{i % 37}\n---\n# Jegyzet {i}\n\n## Rész\nszöveg {i}\n")
    idx = vr.Index(str(V), ["80 Sok"])
    idx.notes()
    t0 = time.perf_counter()
    vr.rank(idx.notes(), "jegyzet rész szöveg t12 automatizálás")
    dt = time.perf_counter() - t0
    check("1000 notes: re-check and ranking under 50 ms", dt < 0.05, f"{dt * 1000:.1f} ms")
    t0 = time.perf_counter()
    idx.notes(force=True)
    dt = time.perf_counter() - t0
    check("1000 notes: a full disk re-check stays well under a second", dt < 0.5, f"{dt * 1000:.1f} ms")


def main() -> int:
    build()
    test_index()
    test_rank()
    test_excerpt()
    test_faults()
    test_review_fixes()
    test_speed()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
