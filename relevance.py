"""Mentett promptok relevanciája az aktuális prompthoz: helyben, függőség nélkül, ~ms alatt.

Kulcsszó-alapú hasonlóság: az aktuális prompt IDF-súlyozott tartalmi szavainak hányad részét
tartalmazza a mentett prompt (lefedettség). Koszinusz helyett, mert az a hosszú mentett
promptokat bünteti: a valódi naplón (2026-10-16) egy hosszú, ugyanarról szóló prompt is a küszöb
alá esett. A ritka közös szó sokat, a mindenhol előforduló („prompt”, „buddy”) keveset ér.
A tartalmi (embedding) hasonlóság helyett kulcsszavas, mert az
embeddinghez új csomag és modell, vagy minden fülváltáskor API-hívás kellene; a mentett
promptok listája ehhez kicsi, és a gépelést nem lassíthatja.

Normalizálás: kisbetű és ékezet nélkül („működik” = „mukodik”), a gyakori magyar és angol
töltelékszavak nélkül (lang.py listái), és könnyű tőképzés: a gyakori végződések leválasztása
(két körben), majd az első STEM_LEN betű. Így a ragozott alakok egy kulcsra esnek („táblázatot”,
„táblázatban” → „tablaz”), de a puszta csonkolással összemosott szavak nem („értekezletről” ≠
„értékelést”, 2026-10-16-i tesztpélda).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

import lang

STEM_LEN = 8             # a tő legfeljebb ennyi betű (a hosszú képzett alakok egy kulcsra)
MIN_STEM = 4             # a végződés leválasztása után legalább ennyi betű maradjon
MIN_TOKEN = 3            # ennél rövidebb szót nem számolunk
MIN_QUERY_TERMS = 2      # ennél kevesebb tartalmi szónál nem szűrünk (minden látszik)
MIN_SCORE = 0.3          # lefedettségi küszöb: az aktuális prompt súlyának legalább ennyi része közös

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _fold(text: str) -> str:
    """Kisbetű, ékezet nélkül (NFKD + az ékezetjelek elhagyása)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


# a prompt-szövegekben gyakori, tartalmat nem hordozó szavak (a lang.py listáin felül)
_EXTRA_STOP = """
kerem kerlek szeretnem szeretnek legyszi segits csinalj nezd alapjan kellene kell lenne tobb
nagyon minel egyik masik ugyanis illetve tehat valamint ezzel azzal amely amelyik ahol amikor
kapcsolatban kapcsolatos vonatkozo eseten
please help using make sure would like could also very more about need want
"""
_STOP = frozenset(_fold(w) for w in lang._HU_WORDS | lang._EN_WORDS) | frozenset(_EXTRA_STOP.split())


# gyakori végződések ékezet nélkül, hosszabb előbb (magyar esetragok, többes szám, tárgyrag;
# angol többes szám és igealakok); nem nyelvtanilag pontos, csak következetes
_SUFFIXES = tuple(sorted("""
aitok eitek ban ben bol rol tol hoz hez nak nek val vel kent ert ig ba be ra re on en ot at et
ok ek ak ai ei ja je ul t k ing ed s
""".split(), key=len, reverse=True))


def stem(word: str) -> str:
    """Könnyű tőképzés (két körben leválasztott végződés, majd legfeljebb STEM_LEN betű)."""
    for _ in range(2):
        for suf in _SUFFIXES:
            if word.endswith(suf) and len(word) - len(suf) >= MIN_STEM:
                word = word[:-len(suf)]
                break
        else:
            break
    return word[:STEM_LEN]


def terms(text: str) -> Counter[str]:
    """A szöveg tartalmi tövei és előfordulásuk."""
    out: Counter[str] = Counter()
    for w in _WORD.findall(_fold(text or "")):
        if len(w) >= MIN_TOKEN and w not in _STOP:
            out[stem(w)] += 1
    return out


def rank(query: str, docs: list[str], min_score: float = MIN_SCORE) -> list[tuple[int, float]] | None:
    """A `query`-hez kapcsolódó dokumentumok (index, pontszám), csökkenő sorrendben.

    None, ha nincs mi alapján szűrni (üres vagy nagyon rövid prompt): ilyenkor a hívó
    mindent mutat, mint eddig. Üres lista, ha egyik dokumentum sem kapcsolódik."""
    q = terms(query)
    if len(q) < MIN_QUERY_TERMS:
        return None
    doc_terms = [terms(d) for d in docs]
    n = len(docs)
    df: Counter[str] = Counter(t for d in doc_terms for t in d)
    # simított IDF; a csak a promptban szereplő szó (df = 0) súlya legfeljebb egy egyszer
    # előfordulóé, hogy az új szavak ne nyomják el a valódi egyezést (mérés: 2026-10-16)
    idf = {t: math.log((n + 1) / (max(df.get(t, 0), 1) + 1)) + 1 for t in q}
    weight = {t: (1 + math.log(c)) * idf[t] for t, c in q.items()}
    total = sum(weight.values()) or 1.0
    out = []
    for i, d in enumerate(doc_terms):
        shared = weight.keys() & d.keys()
        if not shared:
            continue
        score = sum(weight[t] for t in shared) / total     # a prompt súlyának közös része
        if score >= min_score:
            out.append((i, round(score, 3)))
    out.sort(key=lambda x: -x[1])        # stabil: azonos pontszámnál a lista eredeti sorrendje
    return out
