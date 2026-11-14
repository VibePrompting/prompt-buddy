"""The guided card shows one step at a time: this decides which one comes next (no Qt)."""

from __future__ import annotations

GHOST, FIX, QUESTION, READY, SEND, BUSY, IDLE = (
    "ghost", "fix", "question", "ready", "send", "busy", "idle")
READY_SCORE = 70      # the score is green from here too (scoreview.value_color)


def next_step(has_text: bool, ghost: bool, edits: bool, question: bool, busy: bool,
              score: int | None) -> str:
    """The order follows the web page's demo: finish the sentence, refine, question, send.
    busy: an analysis or turning an answer into a sentence is running; calling for send is still early."""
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
