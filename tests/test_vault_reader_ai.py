"""Reading the user's vault, Phase C: the "unsure" test, the candidates, the AI pick, the Picker's AI slot.

Run:
    python tests/test_vault_reader_ai.py

A synthetic vault in a temporary folder; the user's real vault is never touched. No Qt; the model
call (analyzer._ask_full) is replaced by a fake, so no API call is made.
Exit code: 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import analyzer  # noqa: E402
import config  # noqa: E402
import usage  # noqa: E402
import vault_reader as vr  # noqa: E402

FAILS: list[str] = []
V = Path(tempfile.mkdtemp(prefix="pb_vault_ai_"))
ALLOWED = ["10 Webshop", "40 Pénzügyek", "50 Prompt Buddy"]
BODY = "TITKOS-TÖRZSSZÖVEG"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def write(rel: str, text: str) -> Path:
    p = V / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def build() -> None:
    write("10 Webshop/Projekt — MOC.md", f"---\ntags:\n  - webshop\n  - lc\n---\n# Projekt — MOC\n\n## Döntésnapló\n- {BODY}\n")
    write("10 Webshop/Árajánlat sablon.md", f"---\ntags:\n  - lc\n---\n# Árajánlat sablon\n\n{BODY}\n")
    write("40 Pénzügyek/Számla iktatás.md", f"# Számla iktatás\n\n{BODY}\n")
    write("40 Pénzügyek/Szállítói számlák.md", f"# Szállítói számlák\n\n{BODY}\n")
    write("70 Privát/Titok.md", "# Titok\n\nszámla árajánlat\n")
    write("50 Prompt Buddy/Prompt Buddy.md", "# Prompt Buddy\n\n## Döntésnapló\n- d\n")
    write("50 Prompt Buddy/Kontextus/Rólam.md", "# Rólam\n\nszámla\n")
    write("50 Prompt Buddy/Prompt-napló/x.md", "# x\n\nszámla\n")


class Fake:
    """Stands in for analyzer._ask_full: records the call, returns a fixed reply (or raises)."""

    def __init__(self, reply) -> None:
        self.reply, self.calls = reply, []

    def __call__(self, model, system, user, max_tokens, schema=None, effort=None, timeout=None,
                 kind="", cached_prefix=None):
        self.calls.append({"model": model, "system": system, "user": user, "kind": kind,
                           "max_tokens": max_tokens, "schema": schema})
        if isinstance(self.reply, Exception):
            raise self.reply
        return (self.reply if isinstance(self.reply, str) else json.dumps(self.reply)), "end_turn"


def with_fake(reply):
    fake = Fake(reply)
    analyzer._ask_full = fake
    return fake


def test_finder_unsure() -> None:
    print("Finder and the unsure test")
    check("default: local", vr.finder({}) == "local")
    check("ai", vr.finder({"vault_finder": "ai"}) == "ai")
    check("a wrong value: local", vr.finder({"vault_finder": 5}) == "local")
    notes = vr.Index(str(V), ALLOWED).notes()
    a, b = notes[0], notes[1]
    check("no result: unsure", vr.unsure([]) is True)
    check("a weak best: unsure", vr.unsure([(3.0, a)]) is True)
    check("two close ones: unsure", vr.unsure([(9.0, a), (8.0, b)]) is True)
    check("a clear winner: sure", vr.unsure([(9.0, a), (3.0, b)]) is False)
    check("a strong single one: sure", vr.unsure([(9.0, a)]) is False)


def test_candidates() -> None:
    print("Candidates")
    notes = vr.Index(str(V), ALLOWED).notes()
    ranked = vr.rank(notes, "számla iktatás")
    c = vr.candidates(notes, ranked, project="Webshop")
    paths = [n.path for n in c]
    check("the ranked ones come first", paths[:len(ranked)] == [n.path for _, n in ranked][:len(paths)])
    check("no repeats", len(paths) == len(set(paths)))
    check("at most AI_CANDIDATES", len(c) <= vr.AI_CANDIDATES)
    check("padded with the project's folder", any(n.folder == "10 Webshop" for n in c))
    check("never a folder that is not allowed or Prompt Buddy's own",
          all(n.folder != "70 Privát" and "Kontextus" not in str(n.path) and "Prompt-napló" not in str(n.path)
              for n in c))
    many = [vr.Note(Path(f"x{i}.md"), "10 Webshop", f"T{i}", (), (), (), float(i)) for i in range(30)]
    check("a long list is cut", len(vr.candidates(many, [], "")) == vr.AI_CANDIDATES)
    newest = vr.candidates(many, [], "")
    check("padding: the most recently changed first", newest[0].title == "T29", newest[0].title)


def test_ai_pick() -> None:
    print("The AI pick")
    notes = vr.Index(str(V), ALLOWED).notes()
    cands = vr.candidates(notes, vr.rank(notes, "számla"), "")
    cfg = {**config.DEFAULTS, "mode": "api", "suggest_model": "claude-haiku-5-5"}
    orig = analyzer._ask_full
    try:
        fake = with_fake({"picks": [2, 1]})
        got = vr.ai_pick(cfg, "x" * 2000, cands)
        check("the picks, in their order", [n.path for n in got] == [cands[1].path, cands[0].path])
        call = fake.calls[0]
        check("its own usage kind", call["kind"] == "notes", call["kind"])
        check("the suggestion model", call["model"] == "claude-haiku-5-5", call["model"])
        check("at most 600 prompt characters", "x" * 600 in call["user"] and "x" * 601 not in call["user"])
        check("the titles are sent", all(n.title in call["user"] for n in cands))
        check("no note body is sent", BODY not in call["user"])
        check("max tokens", call["max_tokens"] == vr.PICK_MAX_TOKENS)

        with_fake({"picks": [0, 99, "x", 2, 2, -1]})
        got = vr.ai_pick(cfg, "számla", cands)
        check("bad and repeated indexes are dropped", [n.path for n in got] == [cands[1].path])
        with_fake({"picks": [1, 2, 3, 4, 5]})
        check("at most MAX_NOTES", len(vr.ai_pick(cfg, "számla", cands)) == vr.MAX_NOTES)
        with_fake({"picks": []})
        check("an empty list: none", vr.ai_pick(cfg, "számla", cands) == [])
        for bad in ("not json at all", {"other": 1}, {"picks": "1"}, {"picks": [0, 99, "x"]}, [1, 2]):
            with_fake(bad)
            try:
                vr.ai_pick(cfg, "számla", cands)
                raised = False
            except analyzer.AnalysisError:
                raised = True
            check(f"an unusable answer {bad!r} is a failure, not 'none'", raised)
        with_fake(analyzer.AnalysisError("boom"))
        try:
            vr.ai_pick(cfg, "számla", cands)
            raised = False
        except analyzer.AnalysisError:
            raised = True
        check("a provider error propagates", raised)
        fake = with_fake({"picks": [1]})
        check("no candidates: no call", vr.ai_pick(cfg, "számla", []) == [] and not fake.calls)
    finally:
        analyzer._ask_full = orig


def test_picker() -> None:
    print("The Picker's AI slot")
    idx = vr.Index(str(V), ALLOWED)
    p = vr.Picker()
    p.pick(idx, "számla")
    first = p.ai_candidates(idx, "számla")
    check("unsure: candidates once", bool(first) and p.asked)
    check("then never again in the session", p.ai_candidates(idx, "számla") is None)

    q = vr.Picker()
    q.pick(idx, "számla iktatás")
    check("a clear local winner: no candidates", q.ai_candidates(idx, "számla iktatás") is None,
          str([(s, n.title) for s, n in vr.rank(idx.notes(), "számla iktatás")[:3]]))

    gone = write("10 Webshop/Eltűnő jegyzet.md", "# Eltűnő jegyzet\n\nx\n")
    idx2 = vr.Index(str(V), ALLOWED)
    target = next(n for n in idx2.notes() if n.title == "Eltűnő jegyzet")
    moc = next(n for n in idx2.notes() if n.title == "Projekt — MOC")
    p.set_ai([target, moc])
    check("the AI's notes are used", [n.title for n in p.pick(idx2, "számla")] == ["Eltűnő jegyzet", "Projekt — MOC"])
    gone.unlink()
    check("a deleted AI note is dropped", [n.title for n in p.pick(idx2, "számla")] == ["Projekt — MOC"]
          if idx2.notes(force=True) is not None else False)
    p.set_ai([])
    check("the AI said none: no notes", p.pick(idx2, "számla") == [])
    p.set_ai([moc])
    check("an unsure local result keeps the AI's choice", [n.title for n in p.pick(idx2, "számla")] == ["Projekt — MOC"])
    got = [n.title for n in p.pick(idx2, "számla iktatás")]
    check("a sure, clearly better local result replaces the AI's choice", got[:1] == ["Számla iktatás"], str(got))
    check("and the AI is not asked again in this session", p.ai is None and p.asked
          and p.ai_candidates(idx2, "számla") is None)
    p.set_ai([])
    got = [n.title for n in p.pick(idx2, "számla iktatás")]
    check("after 'none', a sure local result is used", got[:1] == ["Számla iktatás"], str(got))
    p.reset()
    check("reset clears the AI slot", p.ai is None and p.asked is False)
    check("after reset: local again", p.pick(idx2, "számla") != [])


def test_usage_kind() -> None:
    print("Usage")
    check("the notes kind is listed", "notes" in usage.KINDS)


def main() -> int:
    build()
    test_finder_unsure()
    test_candidates()
    test_ai_pick()
    test_picker()
    test_usage_kind()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
