"""Language detection for prompts (no dependencies): Hungarian, English, mixed or unknown.

A simple, fast heuristic, because it also runs while typing: the share of Hungarian-specific
letters (ő and ű are the strongest) and common words (stop words). For short text ("" = unsure)
it does not guess; the model then decides ("in the prompt's language").
Code blocks and backtick spans are skipped: their language is not the prompt's language.
"""

from __future__ import annotations

import re

NAMES = {"hu": "magyar", "en": "angol", "mixed": "vegyes (magyar és angol)"}
NAMES_EN = {"hu": "Hungarian", "en": "English", "mixed": "mixed (Hungarian and English)"}
SHORT = {"hu": "HU", "en": "EN", "mixed": "HU+EN"}

# "a" and "is" are common in both languages, so neither list contains them
_HU_WORDS = frozenset("""
az és hogy nem egy meg de csak ami ez azt ha mert vagy már még van lesz kell lehet
mint vagyok vagy vannak ezt ezek azok nekem neked kérlek légyszi írj írd készíts adj mondd
legyen legyenek való szerint után előtt alatt között miatt nélkül számára hogyan miért mit
milyen melyik hol mikor ki kinek mennyi itt ott egyik másik minden semmi valami szeretném
""".split())
_EN_WORDS = frozenset("""
the an and or but are was were be been to of in on for with from by at as it this that
these those i you we they he she my your our their please write make create give tell explain
how why what which where when who can could should would will do does did not no yes if then
than so about into using use need want like just also more most some any all each
""".split())
_STRONG_HU = re.compile(r"[őűŐŰ]")
_HU_CHARS = re.compile(r"[áéíóöúüÁÉÍÓÖÚÜ]")
_CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
MIN_WORDS = 3            # no guess below this many words


def detect(text: str) -> str:
    """'hu' | 'en' | 'mixed' | '' (unsure / empty / another language)."""
    if not text or not text.strip():
        return ""
    clean = _CODE.sub(" ", text)
    words = [w.lower() for w in _WORD.findall(clean)]
    if len(words) < MIN_WORDS:
        return ""
    hu = sum(w in _HU_WORDS for w in words)
    en = sum(w in _EN_WORDS for w in words)
    # accented letters: ő/ű are almost only Hungarian, the others are weaker signs (other languages have them too)
    hu += 2 * len(_STRONG_HU.findall(clean)) + 0.5 * len(_HU_CHARS.findall(clean))
    total = hu + en
    if total < 2:
        return ""                      # e.g. another language, or only names/code: no guess
    share = hu / total
    if share >= 0.75:
        return "hu"
    if share <= 0.25:
        return "en"
    return "mixed"


def instruction(code: str) -> str:
    """Instruction to the model: which language to write in (the user's own language)."""
    if code == "hu":
        return ("PROMPT LANGUAGE: Hungarian. Write every output (question, option, suggestion, rewrite) "
                "in Hungarian, even though these instructions are in English.")
    if code == "en":
        return ("PROMPT LANGUAGE: English. Write every output (question, option, suggestion, rewrite) "
                "in English, even if the MODE, CONTEXT or QUESTION BANK text is in another language.")
    if code == "mixed":
        return ("PROMPT LANGUAGE: mixed (Hungarian and English). Write the output in the prompt's "
                "majority language; keep English technical terms in their original form.")
    return "PROMPT LANGUAGE: unknown. Write every output in the prompt's own language."
