"""Relevance of saved prompts to the current prompt: local, no dependencies, ~ms.

Keyword similarity: the share of the current prompt's IDF-weighted content words that the saved
prompt contains (coverage). Not cosine, because that penalises long saved prompts: on the real
log (2026-10-16) even a long prompt about the same thing fell below the threshold.
A rare shared word is worth a lot, one that appears everywhere („prompt”, „buddy”) little.
Keywords instead of semantic (embedding) similarity, because embeddings would need a new
package and model, or an API call on every tab switch; the saved prompt list is small for that,
and typing must not slow down.

Normalisation: lower case without accents („működik” = „mukodik”), without the common Hungarian
and English filler words (lang.py's lists), and light stemming: common endings are removed
(in two rounds), then the first STEM_LEN letters are kept. So inflected forms share a key
(„táblázatot”, „táblázatban” → „tablaz”), but words that plain truncation would merge do not
(„értekezletről” ≠ „értékelést”, test example of 2026-10-16).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

import lang

STEM_LEN = 8             # a stem has at most this many letters (long derived forms share one key)
MIN_STEM = 4             # at least this many letters must remain after removing an ending
MIN_TOKEN = 3            # shorter words are not counted
MIN_QUERY_TERMS = 2      # below this many content words there is no filtering (everything is shown)
MIN_SCORE = 0.3          # coverage threshold: at least this share of the current prompt's weight must be shared

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _fold(text: str) -> str:
    """Lower case, without accents (NFKD and dropping the combining marks)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


# words common in prompt texts that carry no content (on top of lang.py's lists)
_EXTRA_STOP = """
kerem kerlek szeretnem szeretnek legyszi segits csinalj nezd alapjan kellene kell lenne tobb
nagyon minel egyik masik ugyanis illetve tehat valamint ezzel azzal amely amelyik ahol amikor
kapcsolatban kapcsolatos vonatkozo eseten
please help using make sure would like could also very more about need want
"""
_STOP = frozenset(_fold(w) for w in lang._HU_WORDS | lang._EN_WORDS) | frozenset(_EXTRA_STOP.split())


# common endings without accents, longest first (Hungarian case endings, plural, accusative;
# English plural and verb forms); not grammatically exact, only consistent
_SUFFIXES = tuple(sorted("""
aitok eitek ban ben bol rol tol hoz hez nak nek val vel kent ert ig ba be ra re on en ot at et
ok ek ak ai ei ja je ul t k ing ed s
""".split(), key=len, reverse=True))


def stem(word: str) -> str:
    """Light stemming (endings removed in two rounds, then at most STEM_LEN letters)."""
    for _ in range(2):
        for suf in _SUFFIXES:
            if word.endswith(suf) and len(word) - len(suf) >= MIN_STEM:
                word = word[:-len(suf)]
                break
        else:
            break
    return word[:STEM_LEN]


def terms(text: str) -> Counter[str]:
    """The text's content stems and their counts."""
    out: Counter[str] = Counter()
    for w in _WORD.findall(_fold(text or "")):
        if len(w) >= MIN_TOKEN and w not in _STOP:
            out[stem(w)] += 1
    return out


def rank(query: str, docs: list[str], min_score: float = MIN_SCORE) -> list[tuple[int, float]] | None:
    """Documents related to `query` (index, score), in descending order.

    None if there is nothing to filter by (empty or very short prompt): the caller then
    shows everything, as before. Empty list if no document is related."""
    q = terms(query)
    if len(q) < MIN_QUERY_TERMS:
        return None
    doc_terms = [terms(d) for d in docs]
    n = len(docs)
    df: Counter[str] = Counter(t for d in doc_terms for t in d)
    # smoothed IDF; a word found only in the prompt (df = 0) weighs at most as much as one that
    # occurs once, so new words do not drown the real match (measured 2026-10-16)
    idf = {t: math.log((n + 1) / (max(df.get(t, 0), 1) + 1)) + 1 for t in q}
    weight = {t: (1 + math.log(c)) * idf[t] for t, c in q.items()}
    total = sum(weight.values()) or 1.0
    out = []
    for i, d in enumerate(doc_terms):
        shared = weight.keys() & d.keys()
        if not shared:
            continue
        score = sum(weight[t] for t in shared) / total     # the shared part of the prompt's weight
        if score >= min_score:
            out.append((i, round(score, 3)))
    out.sort(key=lambda x: -x[1])        # stable: at equal scores the list's original order
    return out
