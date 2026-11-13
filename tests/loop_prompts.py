"""Példa loop promptok a Loop engineer mód API-s ellenőrzéséhez (tests/test_loop_mode.py --api).

Mindegyik szándékosan hiányos (nincs kész-feltétel, engedély, megállási pont…). `keep`: a
felhasználó tényei, amelyeknek az átírásban meg kell maradniuk (a `|` egyenértékű alakokat
választ el, pl. „2 mp|2 másodperc”: a 2026-10-20-i futásban a modell kiírta a mértékegységet);
`goal`: kell-e külön /goal kész-feltétel blokk.
"""

LOOP_PROMPTS = [
    {"text": "Refaktoráld a Prompt Buddyt, és írj hozzá teszteket. A tesztek a tests mappában "
             "vannak, és a python tests\\test_relevance.py paranccsal futnak.",
     "keep": ["tests", "test_relevance.py"], "goal": False},
    {"text": "Csinálj egy n8n workflowt, ami a beérkező proforma számlákat feldolgozza, és addig "
             "dolgozz rajta, amíg kész nem lesz.",
     "keep": ["n8n", "proforma"], "goal": False},
    {"text": "Keep fixing the failing tests in src/auth until everything passes, then open a PR.",
     "keep": ["src/auth"], "goal": False},
    {"text": "/goal használatával javítsd ki a 2 mp-es kilépési hibát a tracker.py-ban.",
     "keep": ["tracker.py", "2 mp|2 másodperc"], "goal": True},
    {"text": "Migrate the 12 VBA macros in NBO_Prod_Current.xlam to the new module layout, one by one.",
     "keep": ["12", "NBO_Prod_Current.xlam"], "goal": False},
    {"text": "Írd meg a docs mappába a teljes dokumentációt (telepítés, használat, architektúra), "
             "és addig ne állj le, amíg minden fejezet kész.",
     "keep": ["docs"], "goal": False},
]

# az átírás kötelező szakaszai: (név, kulcsszavak; a prompt nyelvétől függetlenül elég az egyik)
SECTIONS = [
    ("cél és kész-feltétel", ["kész-feltétel", "kész, ha", "késznek", "done", "definition of done",
                              "completion", "success criteria"]),
    ("feladatlista", ["feladatlista", "feladatok", "task list", "tasks"]),
    ("munkarend minden körben", ["munkarend", "minden kör", "minden lépés", "each iteration",
                                 "each loop", "every iteration", "workflow", "each round",
                                 "every round", "each cycle", "every cycle", "per iteration",
                                 "each session", "each pass", "routine"]),
    ("ellenőrzés", ["ellenőrzés", "ellenőrizd", "verification", "verify"]),
    ("engedélyek", ["engedély", "szabad", "permission", "allowed"]),
    ("megállási pontok", ["megáll", "állj meg", "stop", "escalat"]),
    ("keret", ["keret", "budget", "limit"]),
]
