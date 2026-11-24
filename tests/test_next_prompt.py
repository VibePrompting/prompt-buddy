"""Next-prompt suggestions: the settings keys, when an answer counts as finished, the suggestion call.

Run:
    python tests/test_next_prompt.py

No API calls: the model call (analyzer._ask_full) is replaced by a fake that records its arguments;
the journal is written to a temporary folder. Exit code: 0 = all checks passed, 1 = at least one
failed.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="pb_nextprompt_"))
config.CFG_DIR = TMP / "cfg"
config.CFG_PATH = config.CFG_DIR / "config.json"

import analyzer  # noqa: E402
import journal  # noqa: E402
import nextprompt  # noqa: E402
import usage  # noqa: E402

journal.LOG_DIR = TMP / "naplo"
FAILS: list[str] = []
CALLS: list[dict] = []
ANSWER = {"items": []}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def fake_ask_full(model, system, user, max_tokens, schema=None, effort=None, timeout=None,
                  kind="other", cached_prefix=""):
    CALLS.append({"model": model, "system": system, "user": user, "schema": schema, "kind": kind,
                  "max_tokens": max_tokens})
    if isinstance(ANSWER, Exception):
        raise ANSWER
    return json.dumps(ANSWER), "end_turn"


analyzer._ask_full = fake_ask_full


def test_settings() -> None:
    print("Settings keys")
    check("next-prompt suggestions are on by default", config.DEFAULTS["next_suggest"] is True)
    check("its own task model", "suggest_model" in config.MODEL_KEYS
          and config.DEFAULTS["suggest_model"] == "claude-haiku-5-5")
    check("the OpenAI preset", config.PRESETS["openai"]["suggest_model"] == "gpt-6-luna")
    check("the Claude preset", config.PRESETS["anthropic"]["suggest_model"] == "claude-haiku-5-5")
    check("its own cost-log kind", "suggest" in usage.KINDS)
    check("on in api mode", nextprompt.enabled({"mode": "api"}))
    check("off in offline mode", not nextprompt.enabled({"mode": "offline", "next_suggest": True}))
    check("off when switched off", not nextprompt.enabled({"mode": "api", "next_suggest": False}))


def test_watcher() -> None:
    print("When an answer counts as finished")
    w = nextprompt.AnswerWatcher()
    s = nextprompt.STABLE_S
    got = [w.feed("A", "answer", False, t) for t in (0.0, 1.0, s + 0.5)]
    check("a stable tail fires once", got == [None, None, "answer"], str(got))
    check("the same answer does not fire again", w.feed("A", "answer", False, s + 4.0) is None)

    w = nextprompt.AnswerWatcher()
    got = [w.feed("A", "a", False, 0.0), w.feed("A", "ab", False, 2.0), w.feed("A", "ab", False, 2.0 + s - 1.0),
           w.feed("A", "ab", False, 2.0 + s + 0.1)]
    check("a changed tail restarts the clock", got == [None, None, None, "ab"], str(got))

    w = nextprompt.AnswerWatcher()
    got = [w.feed("A", "x", True, t) for t in (0.0, 3.0, 6.0, 10.0)]
    check("busy never fires", got == [None] * 4, str(got))
    check("after busy ends, it fires once stable", w.feed("A", "x", False, 11.0) is None
          and w.feed("A", "x", False, 11.0 + s + 0.1) == "x")

    w = nextprompt.AnswerWatcher()
    w.sent("fix the zip")
    tail = "…the earlier answer\nfix the zip"
    got = [w.feed("A", tail, False, t) for t in (0.0, s + 1.0, 2 * s + 2.0)]
    check("a tail ending with the sent prompt does not fire", got == [None] * 3, str(got))

    w = nextprompt.AnswerWatcher()
    a = [w.feed("A", "same", False, t) for t in (0.0, s + 0.1)]
    b = [w.feed("B", "same", False, t) for t in (10.0, 10.0 + s + 0.1)]
    check("the same answer in another window (app restarted) does not fire again",
          a[-1] == "same" and b[-1] is None, f"{a} {b}")

    w = nextprompt.AnswerWatcher()
    fired = []
    for n, t in enumerate(("chat A", "chat B", "chat A", "chat B", "chat A")):
        at = 100.0 * n
        fired += [w.feed("W", t, False, at), w.feed("W", t, False, at + s + 0.1)]
    check("switching back and forth between chats: each answer fires once",
          [f for f in fired if f] == ["chat A", "chat B"], str([f for f in fired if f]))

    w = nextprompt.AnswerWatcher()
    w.sent("first line\n\nsecond line  ")
    tail = "...the earlier answer\nfirst line\nsecond line\nEdited 15:06"
    got = [w.feed("A", tail, False, t) for t in (0.0, s + 1.0)]
    check("just sent (blank lines, a timestamp under it): does not fire", got == [None, None], str(got))

    w = nextprompt.AnswerWatcher()
    tail = "Pár tipp:\nA 10. pont\n54 minutes ago\nctx 30%"
    a = [w.feed("A", tail, False, t) for t in (0.0, s + 0.1)]
    moved = tail.replace("54", "55").replace("30%", "31%")
    b = [w.feed("A", moved, False, t) for t in (60.0, 61.0, 60.0 + s + 0.1)]
    check("a clock or counter changing is not a new answer", a[-1] == tail and b == [None] * 3, f"{a} {b}")
    check("same_answer ignores numbers", nextprompt.same_answer(tail, moved)
          and not nextprompt.same_answer(tail, tail + "\nmore text"))

    w = nextprompt.AnswerWatcher()
    w.pause()
    got = [w.feed("A", "p", False, t) for t in (0.0, s + 0.1)]
    check("paused: nothing fires", w.paused and got == [None, None], str(got))
    w.resume()
    # the answer seen while paused has been stable all along: it fires at the next poll
    check("resumed: fires again", not w.paused and w.feed("A", "p", False, 20.0) == "p")


def test_suggest() -> None:
    global ANSWER
    print("The suggestion call")
    cfg = {**config.DEFAULTS, "suggest_model": "my-model"}
    ANSWER = {"items": [{"text": "Make the zip file"}, {"text": "  "}, {"text": "make  the ZIP file"},
                        {"text": "x" * 300}, {"text": "Check the .ps1 files"}, {"text": "Third"},
                        {"text": "Fourth"}]}
    tail = "x" * 7000 + "THE-END-OF-THE-ANSWER"
    CALLS.clear()
    items = nextprompt.suggest(tail, cfg, mode="General", context="About me",
                               examples=["mehet", "folytasd"])
    check("at most three; empty, duplicate and overlong items dropped", [i["text"] for i in items]
          == ["Make the zip file", "Check the .ps1 files", "Third"], str(items))
    check("items carry only the text (no score)", all(set(i) == {"text"} for i in items), str(items))
    c = CALLS[-1] if CALLS else {}
    check("one call, kind=suggest, the model from the settings",
          len(CALLS) == 1 and c["kind"] == "suggest" and c["model"] == "my-model", str(c.get("kind")))
    check("the END of a long tail is sent", "THE-END-OF-THE-ANSWER" in c.get("user", "")
          and "x" * (nextprompt.TAIL_CHARS + 1) not in c.get("user", ""))
    check("context and the user's style examples are in the request",
          all(s in c.get("user", "") for s in ("About me", "folytasd")))
    check("the mode is not in the request (its criteria made long prompts)",
          "General" not in c.get("user", ""))
    check("structured answer (schema)", c.get("schema") == nextprompt.SUGGEST_SCHEMA)
    props = nextprompt.SUGGEST_SCHEMA["properties"]["items"]["items"]["properties"]
    check("the schema's items have only a text", set(props) == {"text"}, str(set(props)))
    sysp = c.get("system", "")
    check("the system prompt: 1-3 short, one-sentence messages, no score",
          all(s in sysp for s in ("1-3", "one sentence")) and "score" not in sysp.lower())
    ANSWER = {"items": [{"text": "újraindítottam, most már megjelennek a javaslatok!"}]}
    check("one item is fine", len(nextprompt.suggest("tail", cfg)) == 1)
    # live: three Hungarian suggestions used 686 and 700+ tokens; a cut-off answer shows nothing
    check("room for three long suggestions (no cut-off JSON)", c.get("max_tokens", 0) >= 1500,
          str(c.get("max_tokens")))
    check("the system prompt: the user's next prompt, not the assistant's answer",
          "NEXT" in c.get("system", "") and "not" in c.get("system", "").lower())
    ANSWER = {"nonsense": 1}
    check("an unusable answer gives no items", nextprompt.suggest("tail", cfg) == [])


def test_run() -> None:
    global ANSWER
    print("Errors")
    cfg = dict(config.DEFAULTS)
    w = nextprompt.AnswerWatcher()
    ANSWER = analyzer.AnalysisError("Invalid API key", fatal=True)
    check("a fatal error: no items, suggestions paused", nextprompt.run("tail", cfg, w) == [] and w.paused)
    w = nextprompt.AnswerWatcher()
    ANSWER = analyzer.AnalysisError("The model's answer could not be read")
    check("a non-fatal error: no items, not paused", nextprompt.run("tail", cfg, w) == [] and not w.paused)
    ANSWER = {"items": [{"text": "ok", "score": 80}]}
    check("success passes the items through (an old-format score is ignored)",
          nextprompt.run("tail", cfg, w) == [{"text": "ok"}])


def test_style_examples() -> None:
    print("Style examples from the journal")
    for text, sugg in (("my own prompt", None), ("edited suggestion", {"text": "s", "edited": True}),
                       ("unedited suggestion", {"text": "unedited suggestion", "edited": False})):
        s = journal.new_session("altalanos")
        if sugg:
            s["suggestion"] = sugg
        journal.finish(s, "send", text, None)
    ex = nextprompt.style_examples()
    check("the user's own and edited prompts are examples",
          "my own prompt" in ex and "edited suggestion" in ex, str(ex))
    check("an unedited accepted suggestion is not", "unedited suggestion" not in ex, str(ex))
    long = journal.new_session("altalanos")
    journal.finish(long, "send", "y" * 900, None)
    check("examples are short", all(len(e) <= 200 for e in nextprompt.style_examples()))


def main() -> int:
    test_settings()
    test_watcher()
    test_suggest()
    test_run()
    test_style_examples()
    print("\n" + ("ALL OK" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
