"""Local log (JSONL): every prompt session and the feedback given on the answers.

Raw material for later learning (personalisation, own model). Append-only, never
rewritten: one line = one session or one feedback.
Location: %APPDATA%\\PromptBuddy\\naplo\\YYYY-MM.jsonl (not in the vault, not synced).
"""

from __future__ import annotations

import json
import time
import uuid
from collections import Counter
from pathlib import Path

import config

LOG_DIR = config.CFG_DIR / "naplo"
FEEDBACK_MAX_AGE_S = 24 * 3600
RATINGS = {"jo": "👍 Jó válasz", "kozepes": "😐 Közepes", "ujra": "👎 Újra kellett kérdeznem"}
RATINGS_EN = {"jo": "👍 Good answer", "kozepes": "😐 So-so", "ujra": "👎 I had to ask again"}


def rating_label(key: str, lang: str = "hu") -> str:
    """The feedback label in the requested language (for vault notes); the key itself if unknown."""
    return (RATINGS_EN if lang == "en" else RATINGS).get(key, key)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _append(obj: dict) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"{time.strftime('%Y-%m')}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_all() -> list[dict]:
    rows: list[dict] = []
    if not LOG_DIR.exists():
        return rows
    for path in sorted(LOG_DIR.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue   # truncated line: skipped, the rest stays valid
    return rows


def new_session(mode: str, source: str = "segéd") -> dict:
    return {"type": "session", "id": uuid.uuid4().hex[:12], "started": _now(), "mode": mode,
            "source": source, "analyses": [], "answers": [], "rewrites": [], "saved": False}


def add_analysis(s: dict, text: str, res: dict, mode: str = "", latency_ms: dict | None = None) -> None:
    """Scoring and questions come from separate calls: the score may be missing (None)
    if the questions arrived first; set_score() fills it in later."""
    s["analyses"].append({"t": _now(), "text": text, "mode": mode,
                          "score": res.get("score"), "scores": res.get("scores"),
                          "provider": res.get("provider"), "compare": res.get("compare"),
                          "fallback": res.get("fallback"),
                          "latency_ms": latency_ms or {},
                          "questions": [{"id": q.get("id", ""), "q": q["question"],
                                         "options": q["options"], "multi": q.get("multi", False)}
                                        for q in res["questions"]],
                          "filled": res.get("filled", []),
                          "covered": res.get("covered", [])})


def set_score(s: dict, text: str, res: dict, latency_ms: int) -> None:
    """Write a late-arriving score into the last analysis with the same text."""
    if s["analyses"] and s["analyses"][-1]["text"] == text and s["analyses"][-1]["score"] is None:
        a = s["analyses"][-1]
        a["score"], a["scores"] = res["score"], res["scores"]
        a.update({"provider": res.get("provider"), "compare": res.get("compare"),
                  "fallback": res.get("fallback")})
        a["latency_ms"]["score"] = latency_ms


def add_edit(s: dict, level: int, edit: dict, status: str) -> None:
    """Outcome of an automatic fix: "elfogadva" / "elvetve" (for learning: category x level)."""
    s.setdefault("edits", []).append({"level": level, "op": edit["op"], "category": edit["category"],
                                      "find": edit["find"], "replace": edit["replace"],
                                      "status": status, "t": _now()})


def add_answers(s: dict, answers: dict[str, str]) -> None:
    """Answers to the questions (with question ids, for learning).

    An answered question stays on the panel across several analyses, so its id is
    looked up in all analyses so far, not only the latest one.
    """
    if not s["analyses"]:
        return
    ids = {q["q"]: q["id"] for a in s["analyses"] for q in a["questions"]}
    known = {(a["q"], a["a"]) for a in s["answers"]}
    for q, a in answers.items():
        if (q, a) not in known:
            s["answers"].append({"id": ids.get(q, "kontextus" if "(forrás:" in a else ""),
                                 "q": q, "a": a})


def finish(s: dict, action: str, final_text: str, final_scores: dict | None) -> None:
    """action: "send" | "paste" | "abandon" | "quit" (saved on quit, not sent)."""
    last_qs = s["analyses"][-1]["questions"] if s["analyses"] else []
    answered = {a["q"] for a in s["answers"]}
    s.update({
        "ended": _now(), "action": action, "final_text": final_text,
        "final_score": final_scores["score"] if final_scores else None,
        "final_scores": final_scores["scores"] if final_scores else None,
        "skipped": [q["id"] or q["q"] for q in last_qs if q["q"] not in answered],
    })
    _append(s)


def feedback(session_id: str, rating: str) -> None:
    _append({"type": "feedback", "session": session_id, "rating": rating, "t": _now()})


def pending_feedback() -> dict | None:
    """The last sent session, if it has no feedback yet (and is recent)."""
    rows = read_all()
    rated = {r["session"] for r in rows if r.get("type") == "feedback"}
    for r in reversed(rows):
        if r.get("type") == "session" and r.get("action") == "send":
            if r["id"] in rated:
                return None
            try:
                age = time.time() - time.mktime(time.strptime(r["ended"], "%Y-%m-%dT%H:%M:%S"))
            except (KeyError, ValueError):
                return None
            return r if age < FEEDBACK_MAX_AGE_S else None
    return None


def stats() -> dict:
    rows = read_all()
    sessions = [r for r in rows if r.get("type") == "session"
                and r.get("action") not in ("abandon", "quit")]
    fb = Counter(r["rating"] for r in rows if r.get("type") == "feedback")
    rewrites = [w for s in sessions for w in s["rewrites"]]
    gains = [s["final_score"] - s["analyses"][0]["score"] for s in sessions
             if s.get("final_score") is not None and s["analyses"]
             and s["analyses"][0].get("score") is not None]
    skipped = Counter(i for s in sessions for i in s.get("skipped", []))
    return {
        "prompts": len(sessions),
        "sent": sum(s.get("action") == "send" for s in sessions),
        "rewrites": len(rewrites),
        "accepted": sum(w.get("accepted") is True for w in rewrites),
        "avg_gain": round(sum(gains) / len(gains), 1) if gains else None,
        "feedback": dict(fb),
        "top_skipped": skipped.most_common(3),
    }
