"""Nyelvfelismerés a promptokhoz (függőség nélkül): magyar, angol, vegyes vagy ismeretlen.

Egyszerű, gyors heurisztika, mert gépelés közben is fut: magyar-specifikus betűk (ő, ű a
legerősebbek) és gyakori szavak (stopszavak) aránya. Rövid szövegnél ("" = bizonytalan)
nem tippel, ilyenkor a modell maga dönt ("a prompt nyelvén").
A kódblokkokat és a backtickes részeket kihagyja: azok nyelve nem a prompt nyelve.
"""

from __future__ import annotations

import re

NAMES = {"hu": "magyar", "en": "angol", "mixed": "vegyes (magyar és angol)"}
NAMES_EN = {"hu": "Hungarian", "en": "English", "mixed": "mixed (Hungarian and English)"}
SHORT = {"hu": "HU", "en": "EN", "mixed": "HU+EN"}

# az "a" és az "is" mindkét nyelvben gyakori, ezért egyik listában sincs benne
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
MIN_WORDS = 3            # ennél kevesebb szóból nem tippelünk


def detect(text: str) -> str:
    """'hu' | 'en' | 'mixed' | '' (bizonytalan / üres / más nyelv)."""
    if not text or not text.strip():
        return ""
    clean = _CODE.sub(" ", text)
    words = [w.lower() for w in _WORD.findall(clean)]
    if len(words) < MIN_WORDS:
        return ""
    hu = sum(w in _HU_WORDS for w in words)
    en = sum(w in _EN_WORDS for w in words)
    # ékezetes betűk: az ő/ű szinte csak magyar, a többi gyengébb jel (más nyelvekben is van)
    hu += 2 * len(_STRONG_HU.findall(clean)) + 0.5 * len(_HU_CHARS.findall(clean))
    total = hu + en
    if total < 2:
        return ""                      # pl. más nyelv, vagy csak nevek/kód: nem tippelünk
    share = hu / total
    if share >= 0.75:
        return "hu"
    if share <= 0.25:
        return "en"
    return "mixed"


def instruction(code: str) -> str:
    """Utasítás a modellnek: milyen nyelven írjon (a felhasználó eredeti nyelvén)."""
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
