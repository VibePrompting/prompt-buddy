"""Az irányított kártya egyszerre egy lépést mutat: itt dől el, melyik a következő (Qt nélkül)."""

from __future__ import annotations

GHOST, FIX, QUESTION, READY, SEND, BUSY, IDLE = (
    "ghost", "fix", "question", "ready", "send", "busy", "idle")
READY_SCORE = 70      # innen zöld a pontszám is (scoreview.value_color)


def next_step(has_text: bool, ghost: bool, edits: bool, question: bool, busy: bool,
              score: int | None) -> str:
    """A sorrend a weblap bemutatója: mondat befejezése, pontosítás, kérdés, küldés.
    busy: fut az elemzés vagy egy válasz mondattá alakítása, a küldésre hívás még korai."""
    if not has_text:
        return IDLE
    if ghost:
        return GHOST
    if edits:
        return FIX
    if question:
        return QUESTION
    if busy:
        return BUSY
    if score is None:
        return IDLE
    return READY if score >= READY_SCORE else SEND
