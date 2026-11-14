"""Learning from the log: which suggestion categories and question types are worth showing.

Per category (e.g. "helyesiras") and per question id (e.g. "kozonseg") a Beta distribution
of the acceptance probability: Beta(1 + accepted, 1 + rejected); older events lose half their
weight every 30 days. Shown by Thompson sampling: what you regularly reject comes less and less
often, but still now and then (exploration), so it notices if your habits change.
Starting point: the "Beta-Thompson gate" proposal of the deep-research report (2026-10-14).

The learned preferences also go to the model as a short text (preference_text), so it avoids
what you dislike already when writing a suggestion.
"""

from __future__ import annotations

import random
import time
from collections import defaultdict
from dataclasses import dataclass

import analyzer
import journal

HALF_LIFE_DAYS = 30
SHOW_THRESHOLD = 0.25        # below this sampled acceptance chance it is not shown
MIN_EVIDENCE = 3.0           # below this many (weighted) events it is always shown (nothing to build on yet)
GENERIC_QUESTION_IDS = {"egyedi", ""}   # these are not a type; no learning on them


@dataclass
class Stat:
    accepted: float = 0.0
    rejected: float = 0.0

    @property
    def n(self) -> float:
        return self.accepted + self.rejected

    @property
    def mean(self) -> float:
        return (1 + self.accepted) / (2 + self.n)


def _age_weight(t: str) -> float:
    try:
        age_days = (time.time() - time.mktime(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S"))) / 86400
    except (TypeError, ValueError):
        return 1.0
    return 0.5 ** (max(age_days, 0) / HALF_LIFE_DAYS)


class Learner:
    def __init__(self) -> None:
        self.edits: dict[str, Stat] = defaultdict(Stat)
        self.questions: dict[str, Stat] = defaultdict(Stat)
        self._rng = random.Random()

    def refresh(self) -> None:
        """Re-read the whole log (fast up to a few thousand lines)."""
        edits: dict[str, Stat] = defaultdict(Stat)
        questions: dict[str, Stat] = defaultdict(Stat)
        try:
            rows = journal.read_all()
        except OSError:
            return
        for s in rows:
            if s.get("type") != "session":
                continue
            w = _age_weight(s.get("ended") or s.get("started", ""))
            for e in s.get("edits", []):
                if e.get("status") == "elfogadva":
                    edits[e["category"]].accepted += w
                elif e.get("status") == "elvetve":
                    edits[e["category"]].rejected += w
            for a in s.get("answers", []):
                qid = a.get("id", "")
                if qid in GENERIC_QUESTION_IDS or qid == "kontextus":
                    continue
                if a.get("a") == "(mindegy)":
                    questions[qid].rejected += w
                else:
                    questions[qid].accepted += w
            for qid in s.get("skipped", []):
                if qid not in GENERIC_QUESTION_IDS:
                    questions[qid].rejected += w * 0.5   # skipping is a weaker signal than "doesn't matter"
        self.edits, self.questions = edits, questions

    def _show(self, st: Stat | None) -> bool:
        if st is None or st.n < MIN_EVIDENCE:
            return True
        return self._rng.betavariate(1 + st.accepted, 1 + st.rejected) >= SHOW_THRESHOLD

    def allow_edit(self, category: str) -> bool:
        return self._show(self.edits.get(category))

    def allow_question(self, qid: str) -> bool:
        if qid in GENERIC_QUESTION_IDS:
            return True
        return self._show(self.questions.get(qid))

    def preference_text(self) -> str:
        """Short summary of the learned habits for the model (appended to the context)."""
        lines = []
        for cat, st in sorted(self.edits.items(), key=lambda kv: kv[1].mean):
            if st.n < MIN_EVIDENCE:
                continue
            label = analyzer.CATEGORY_LABELS_EN.get(cat, cat)
            if st.mean < 0.35:
                lines.append(f"- The user mostly rejects '{label}' suggestions: only suggest one "
                             f"if it would really hurt Claude's answer.")
            elif st.mean > 0.7:
                lines.append(f"- The user mostly accepts '{label}' suggestions.")
        for qid, st in sorted(self.questions.items(), key=lambda kv: kv[1].mean):
            if st.n >= MIN_EVIDENCE and st.mean < 0.35:
                lines.append(f"- The user mostly skips '{qid}' questions; do not ask unless you must.")
        return ("### Learned habits (from the log)\n" + "\n".join(lines)) if lines else ""

    def summary_rows(self, lang: str = "hu") -> list[tuple[str, str, float, float, float]]:
        """(kind, name, accepted, rejected, mean) – for the weekly summary, in the requested language."""
        en = lang == "en"
        labels = analyzer.CATEGORY_LABELS_EN if en else analyzer.CATEGORY_LABELS
        rows = [("suggestion" if en else "javaslat", labels.get(c, c), s.accepted, s.rejected, s.mean)
                for c, s in self.edits.items()]
        rows += [("question" if en else "kérdés", q, s.accepted, s.rejected, s.mean)
                 for q, s in self.questions.items()]
        return sorted(rows, key=lambda r: r[4])
