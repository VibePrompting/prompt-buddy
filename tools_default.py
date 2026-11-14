"""Default content of the skill suggestions keyword note (`Skill-ajánló.md` / `Skill suggestions.md`).

vault.ensure() writes it only if the note does not exist yet; afterwards it belongs to the user.
The "mikor/when" sentences and the keywords were written by hand from the skills' descriptions (2026-11-13).
"""

DEFAULT_TOOLS_NOTE = """\
---
tags: [prompt-buddy, skill-ajanlo]
created: {date}
{felelos}aliases: [Skill-ajánló, Skill-kulcsszavak]
tipus: utmutato
status: aktiv
---
# Skill-ajánló

A Prompt Buddy gépelés közben ezekből ajánl skillt, parancsot vagy agentet (Ctrl+Space:
beilleszt, Ctrl+Shift+Space: elvet). Minden `##` szakasz egy elem; a cím az azonosító, ahogy a Claude Code ismeri.

Mezők: `típus` (skill | command | agent), `felület` (claude-code | claude-ai | mind),
`mikor` / `when` (mikor érdemes használni – ez jelenik meg az ajánlásban), `kulcsszavak`
(pontosvesszővel, magyarul és angolul; több szavas is lehet: akkor talál, ha minden szava benne
van a promptban), `beépített: igen` (a Claude Code része, nincs külön telepítve),
`forrás` (kézi | generált – a generáltat az automatikus kulcsszavak írták, nyugodtan átírhatod).
Szabadon szerkesztheted; az app a meglévő bejegyzéseket soha nem írja felül, csak újakat fűz a végére.

## superpowers:brainstorming
- típus: skill
- felület: claude-code
- mikor: Új funkció, terv vagy ötlet kidolgozása előtt, amíg a cél még nem tiszta – kérdésekkel tisztázza, mit akarsz.
- when: Before building a feature, plan or idea while the goal is still fuzzy – it asks questions to pin it down.
- kulcsszavak: ötlet; ötletel; tervez; új funkció; kitalál; brainstorm; idea; design; new feature; feature
- forrás: kézi

## superpowers:writing-plans
- típus: skill
- felület: claude-code
- mikor: Ha már tudod, mit kell építeni, és lépésenkénti megvalósítási terv kell kód előtt.
- when: When the requirements are clear and you need a step-by-step implementation plan before coding.
- kulcsszavak: megvalósítási terv; lépésenként; implementation plan; ütemterv; részfeladat; plan; lépések; tasks
- forrás: kézi

## superpowers:executing-plans
- típus: skill
- felület: claude-code
- mikor: Egy kész megvalósítási terv végrehajtására, lépésenként, ebben a sessionben.
- when: To execute a written implementation plan task by task in this session.
- kulcsszavak: terv végrehajtása; hajtsd végre; execute plan; implementáld a tervet; folytasd a tervet; run the plan; plan
- forrás: kézi

## superpowers:subagent-driven-development
- típus: skill
- felület: claude-code
- mikor: Ha egy tervet lépésenként külön segédekkel és ellenőrzéssel akarsz végrehajtatni.
- when: To execute a plan with a fresh subagent per task and a review after each.
- kulcsszavak: subagent; segédek; párhuzamos feladatok; lépésenkénti ellenőrzés; independent tasks; részfeladatok; review each task
- forrás: kézi

## superpowers:dispatching-parallel-agents
- típus: skill
- felület: claude-code
- mikor: Ha 2 vagy több független feladatot egyszerre, párhuzamosan lehetne elvégezni.
- when: When two or more independent tasks could run in parallel.
- kulcsszavak: párhuzamos; egyszerre; független feladatok; parallel; agents; több feladat; concurrently
- forrás: kézi

## superpowers:test-driven-development
- típus: skill
- felület: claude-code
- mikor: Új funkció vagy hibajavítás kódolásakor, ha előbb tesztet akarsz írni (TDD).
- when: When implementing a feature or bugfix and you want tests written first (TDD).
- kulcsszavak: teszt; tesztel; tdd; unit teszt; test first; tests; test; tesztvezérelt
- forrás: kézi

## superpowers:systematic-debugging
- típus: skill
- felület: claude-code
- mikor: Hiba, elbukó teszt vagy váratlan működés esetén, mielőtt javítanál – a gyökérokot keresi.
- when: On a bug, failing test or unexpected behaviour, before proposing a fix – it hunts the root cause.
- kulcsszavak: hiba; hibát; nem működik; elbukik; összeomlik; bug; debug; error; crash; failing; hibakeresés; nem megy
- forrás: kézi

## superpowers:verification-before-completion
- típus: skill
- felület: claude-code
- mikor: Mielőtt késznek mondanál valamit, commitolnál vagy PR-t nyitnál – bizonyítékot kér.
- when: Before claiming work is done, committing or opening a PR – it demands evidence.
- kulcsszavak: ellenőrizd; kész van; működik-e; verify; bizonyíték; done; tényleg működik; check it works
- forrás: kézi

## superpowers:requesting-code-review
- típus: skill
- felület: claude-code
- mikor: Egy nagyobb funkció végén vagy befésülés előtt, ha független kódellenőrzést kérsz.
- when: After a major feature or before merging, to request an independent code review.
- kulcsszavak: kódellenőrzés; nézd át; review; code review; átnézés; merge előtt; befésülés előtt; ellenőrizd a kódot
- forrás: kézi

## superpowers:receiving-code-review
- típus: skill
- felület: claude-code
- mikor: Ha kódellenőrzési visszajelzést kaptál, és alaposan, nem vakon akarod feldolgozni.
- when: When you received code review feedback and want to handle it rigorously, not blindly.
- kulcsszavak: visszajelzés; review megjegyzés; kódellenőrzés eredménye; feedback; review comments; észrevételek; reviewer
- forrás: kézi

## superpowers:finishing-a-development-branch
- típus: skill
- felület: claude-code
- mikor: Ha egy fejlesztési ág kész, a tesztek zöldek, és dönteni kell: merge, PR vagy takarítás.
- when: When a branch is finished and tests pass, to decide how to integrate it (merge, PR, cleanup).
- kulcsszavak: ág lezárása; befésül; merge; pull request; branch kész; lezár; finish branch; integrate
- forrás: kézi

## superpowers:using-git-worktrees
- típus: skill
- felület: claude-code
- mikor: Ha elkülönített munkaterület kell egy új fejlesztéshez, a mostani munka megzavarása nélkül.
- when: When new feature work needs an isolated workspace without disturbing the current one.
- kulcsszavak: worktree; elkülönített; külön munkaterület; isolated; git worktree; párhuzamos ág; workspace
- forrás: kézi

## superpowers:writing-skills
- típus: skill
- felület: claude-code
- mikor: Új skill írásához vagy egy meglévő szerkesztéséhez és kipróbálásához.
- when: To create a new skill or edit and test an existing one.
- kulcsszavak: skill írás; új skill; skillt; skill; write skill; create skill; szerkessz skillt
- forrás: kézi

## superpowers:using-superpowers
- típus: skill
- felület: claude-code
- mikor: Ha nem tudod, melyik superpowers-skill illik a feladathoz – bemutatja, hogyan választ.
- when: When unsure which superpowers skill fits – it explains how to pick one.
- kulcsszavak: superpowers; melyik skill; skillek; which skill; skill list; hogyan használjam
- forrás: kézi

## superpowers:diagnosing-superpowers
- típus: skill
- felület: claude-code
- mikor: Ha egy session rosszul ment (ismétlés, drága, nem indult a skill), és tudni akarod, miért.
- when: When a session went wrong (repeated work, too expensive, skill didn't fire) and you want to know why.
- kulcsszavak: miért drága; rosszul ment; session; nem indult; diagnose; too expensive; why; bug report
- forrás: kézi

## frontend-design:frontend-design
- típus: skill
- felület: claude-code
- mikor: Új felület vagy képernyő tervezésekor, ha egyedi, átgondolt látványt szeretnél.
- when: When designing a new UI or screen and you want a distinctive, deliberate look.
- kulcsszavak: felület; dizájn; kinézet; képernyő; ui; design; frontend; layout; stílus; szép
- forrás: kézi

## anthropic-skills:docx
- típus: skill
- felület: mind
- mikor: Word-dokumentum (.docx) készítéséhez, szerkesztéséhez vagy olvasásához.
- when: To create, edit or read a Word document (.docx).
- kulcsszavak: word; docx; word dokumentum; dokumentum; document; levél; jelentés word
- forrás: kézi

## anthropic-skills:xlsx
- típus: skill
- felület: mind
- mikor: Excel-táblázat (.xlsx, .csv) készítéséhez, javításához vagy elemzéséhez.
- when: To create, fix or analyse a spreadsheet (.xlsx, .csv).
- kulcsszavak: excel; xlsx; táblázat; csv; spreadsheet; munkalap; képlet
- forrás: kézi

## anthropic-skills:pptx
- típus: skill
- felület: mind
- mikor: PowerPoint-prezentáció (.pptx) készítéséhez vagy szerkesztéséhez.
- when: To create or edit a PowerPoint deck (.pptx).
- kulcsszavak: powerpoint; pptx; prezentáció; diasor; dia; slides; presentation
- forrás: kézi

## anthropic-skills:pdf
- típus: skill
- felület: mind
- mikor: PDF-fájlok olvasásához, összefűzéséhez, szétvágásához, kitöltéséhez vagy készítéséhez.
- when: To read, merge, split, fill or create PDF files.
- kulcsszavak: pdf; pdf-et; pdf fájl; összefűz; űrlap; merge pdf; ocr
- forrás: kézi

## anthropic-skills:docs
- típus: skill
- felület: mind
- mikor: Megosztható, szerkeszthető dokumentum (jelentés, terv, útmutató) készítéséhez a Claude-ban.
- when: To create a shareable, editable document (report, plan, guide) in Claude.
- kulcsszavak: dokumentum; jelentés; útmutató; összefoglaló dokumentum; doc; report; guide; memo
- forrás: kézi

## anthropic-skills:google-workspace
- típus: skill
- felület: mind
- mikor: Google Docs, Sheets vagy Slides fájl létrehozásához vagy módosításához a Drive-on.
- when: To create or change a Google Doc, Sheet or Slides file in Drive.
- kulcsszavak: google; google docs; google sheets; drive; google slides; gdoc; sheets; google táblázat; google dokumentum
- forrás: kézi

## anthropic-skills:deep-research
- típus: skill
- felület: mind
- mikor: Több forrásból álló alapos kutatáshoz és összefoglaló jelentéshez (piac, trend, összehasonlítás).
- when: For thorough multi-source research and a written report (market, trends, comparison).
- kulcsszavak: kutatás; kutass; összehasonlít; piac; trend; research; források; elemzés; compare
- forrás: kézi

## anthropic-skills:grill-me
- típus: skill
- felület: mind
- mikor: Ha egy tervedet alaposan ki akarod kérdeztetni, mielőtt elköteleződsz mellette.
- when: To have a plan grilled with questions before committing to it.
- kulcsszavak: kérdezz ki; faggass; teszteld a tervem; grill; challenge; kritika; gyenge pont
- forrás: kézi

## anthropic-skills:skill-creator
- típus: skill
- felület: mind
- mikor: Új skill létrehozásához, javításához vagy a teljesítménye méréséhez.
- when: To create, improve or benchmark a skill.
- kulcsszavak: skill; új skill; skill készítés; skill creator; create skill; skillt; eval
- forrás: kézi

## anthropic-skills:obsidian-export
- típus: skill
- felület: mind
- mikor: A beszélgetés fontos részeinek (döntések, teendők) mentéséhez az Obsidian-vaultba.
- when: To save the important parts of a conversation (decisions, todos) into the Obsidian vault.
- kulcsszavak: obsidian; mentsd el; vault; jegyzet; exportáld; second brain; brain dump; note
- forrás: kézi

## anthropic-skills:nbo-automation
- típus: skill
- felület: mind
- mikor: Excel-makrós (VBA) automatizáláshoz és bővítmények (xlam) írásához, javításához.
- when: For Excel macro (VBA) automation and writing or fixing add-ins (xlam).
- kulcsszavak: makró; vba; xlam; excel bővítmény; macro; add-in
- forrás: kézi

## anthropic-skills:ax2009-po-rogzites
- típus: skill
- felület: mind
- mikor: Beszerzési rendelés rögzítéséhez egy ERP-rendszerben (AX2009).
- when: To enter a purchase order in an ERP system (AX2009).
- kulcsszavak: ax2009; erp; beszerzési rendelés; purchase order; rendelés rögzítés
- forrás: kézi

## anthropic-skills:morning
- típus: skill
- felület: mind
- mikor: A reggeli áttekintő (morning brief) megjelenítéséhez vagy rendszeres beállításához.
- when: To show your morning brief or set it up as a recurring task.
- kulcsszavak: reggeli; morning brief; napi áttekintés; reggel; daily brief; morning
- forrás: kézi

## anthropic-skills:import-memory
- típus: skill
- felület: mind
- mikor: Egy másik AI-asszisztensből exportált memória betöltéséhez a Claude memóriájába.
- when: To import a memory export from another AI assistant into Claude's memory.
- kulcsszavak: memória; import; chatgpt memória; memory; emlékezzen; importáld; export
- forrás: kézi

## anthropic-skills:chrome-browser
- típus: skill
- felület: mind
- mikor: Ha a Claude a saját Chrome-odban, a bejelentkezéseiddel dolgozzon egy weboldalon.
- when: When Claude should work on a website in your own Chrome with your sign-ins.
- kulcsszavak: chrome; böngésző; weboldal; kattints; browser; website; nyisd meg az oldalt
- forrás: kézi

## anthropic-skills:built-in-browser
- típus: skill
- felület: mind
- mikor: Ha a Claude desktop beépített böngészőjében kell egy weboldalt megnyitni vagy használni.
- when: To open or use a website in the Claude desktop's built-in browser pane.
- kulcsszavak: beépített böngésző; böngésző; weboldal; browser pane; in-app browser; website
- forrás: kézi

## anthropic-skills:computer-use
- típus: skill
- felület: mind
- mikor: Ha a Claude egy asztali alkalmazást kezeljen a gépeden (kattintás, gépelés, képernyőkép).
- when: When Claude should operate a desktop app on your computer (click, type, screenshot).
- kulcsszavak: asztali alkalmazás; képernyő; kattints; computer use; desktop app; képernyőkép; screenshot
- forrás: kézi

## code-review
- típus: command
- felület: claude-code
- beépített: igen
- mikor: A mostani változtatások (diff) vagy egy PR hibakereső átnézéséhez.
- when: To review the current diff or a PR for correctness bugs.
- kulcsszavak: kódellenőrzés; review; code review; diff; hibát keress a kódban; átnézés; kódot; merge
- forrás: kézi

## simplify
- típus: command
- felület: claude-code
- beépített: igen
- mikor: A megváltozott kód egyszerűsítéséhez, tisztításához (nem hibakeresés).
- when: To simplify and clean up the changed code (not bug hunting).
- kulcsszavak: egyszerűsít; tisztítsd; refaktor; simplify; cleanup; refactor; duplikáció; átláthatóbb
- forrás: kézi

## security-review
- típus: command
- felület: claude-code
- beépített: igen
- mikor: A mostani változtatások biztonsági átnézéséhez.
- when: To run a security review of the pending changes.
- kulcsszavak: biztonság; biztonsági; sérülékenység; security; vulnerability; jelszó; titok; injection
- forrás: kézi

## init
- típus: command
- felület: claude-code
- beépített: igen
- mikor: Egy repóhoz CLAUDE.md fájl készítéséhez, ami leírja a kódbázist.
- when: To create a CLAUDE.md file that documents the codebase.
- kulcsszavak: claude.md; dokumentáld a repót; init; kódbázis leírás; codebase docs; új repó; onboarding
- forrás: kézi

## loop
- típus: command
- felület: claude-code
- beépített: igen
- mikor: Ha valamit ismételten, időközönként kell futtatni vagy figyelni (pl. 5 percenként).
- when: To run or poll something repeatedly on an interval (e.g. every 5 minutes).
- kulcsszavak: ismételten; percenként; figyeld; időközönként; loop; every; poll; folyamatosan
- forrás: kézi

## schedule
- típus: command
- felület: claude-code
- beépített: igen
- mikor: Ütemezett, időzített feladat (cron) beállításához vagy egyszeri későbbi futtatáshoz.
- when: To set up a scheduled (cron) agent or a one-off run later.
- kulcsszavak: ütemez; időzít; minden reggel; holnap; schedule; cron; naponta; hetente
- forrás: kézi

## claude-api
- típus: command
- felület: claude-code
- beépített: igen
- mikor: Claude API-t vagy Anthropic SDK-t használó kód írásához (modell, ár, caching, tool use).
- when: To write code that uses the Claude API or Anthropic SDK (models, pricing, caching, tool use).
- kulcsszavak: claude api; anthropic; sdk; api hívás; prompt caching; modell; tokens; api
- forrás: kézi

## run
- típus: command
- felület: claude-code
- beépített: igen
- mikor: A projekt alkalmazásának elindításához, hogy lásd a változást működés közben.
- when: To launch the project's app and see a change working.
- kulcsszavak: indítsd el; futtasd; app; run; launch; képernyőkép; működés közben; start the app
- forrás: kézi

## fewer-permission-prompts
- típus: command
- felület: claude-code
- beépített: igen
- mikor: Ha túl sok engedélykérés jön, és a gyakori, csak olvasó parancsokat engedélyeznéd.
- when: When there are too many permission prompts and you want to allowlist common read-only commands.
- kulcsszavak: engedély; engedélykérés; permission; allowlist; jóváhagyás; túl sok kérdés; prompts
- forrás: kézi

## update-config
- típus: command
- felület: claude-code
- beépített: igen
- mikor: A Claude Code beállításainak (settings.json, hookok, engedélyek, környezeti változók) módosításához.
- when: To change Claude Code settings (settings.json, hooks, permissions, env vars).
- kulcsszavak: beállítás; settings.json; hook; mindig amikor; permission; config; környezeti változó; env
- forrás: kézi

## Explore
- típus: agent
- felület: claude-code
- beépített: igen
- mikor: Ha sok fájlban kell keresni, és csak a válasz kell (hol van, hogyan működik), nem a fájlok.
- when: When finding something means sweeping many files and you only need the answer.
- kulcsszavak: keresd meg; melyik fájl; find; where is; search the codebase; kódbázisban; a projektben; feltérképez
- forrás: kézi

## Plan
- típus: agent
- felület: claude-code
- beépített: igen
- mikor: Megvalósítási stratégia és érintett fájlok feltérképezéséhez egy nagyobb változtatás előtt.
- when: To design an implementation strategy and find the affected files before a larger change.
- kulcsszavak: architektúra; megvalósítás módja; érintett fájlok; architecture; strategy; approach; nagyobb változtatás
- forrás: kézi

## general-purpose
- típus: agent
- felület: claude-code
- beépített: igen
- mikor: Összetett, több lépéses kutatáshoz vagy kereséshez, ha nem biztos, hol a válasz.
- when: For complex multi-step research or searches when you're not sure where the answer is.
- kulcsszavak: összetett keresés; derítsd ki; nézz utána; investigate; research; több lépés; figure out
- forrás: kézi
"""


_EN_HEAD = """\
---
tags: [prompt-buddy, skill-suggestions]
created: {date}
{felelos}aliases: [Skill suggestions, Skill keywords]
type: guide
---
# Skill suggestions

While you type, Prompt Buddy suggests a skill, command or agent from this list (Ctrl+Space:
insert, Ctrl+Shift+Space: dismiss). Every `##` section is one item; the heading is its id, as
Claude Code knows it.

Fields: `type` (skill | command | agent), `surface` (claude-code | claude-ai | all),
`when` / `mikor` (when it is worth using, in English / Hungarian – shown with the suggestion),
`keywords` (separated by semicolons, English and Hungarian; a phrase matches when all its words are
in the prompt), `builtin: yes` (part of Claude Code, not installed separately),
`source` (manual | generated – generated ones were written by the auto keywords; feel free to edit).
Edit freely; the app never overwrites existing entries, it only appends new ones at the end.
"""

# start of a Hungarian field-name line -> English (the "mikor" and "when" lines stay)
_EN_KEYS = (("- típus:", "- type:"), ("- felület: mind", "- surface: all"), ("- felület:", "- surface:"),
            ("- kulcsszavak:", "- keywords:"), ("- forrás: kézi", "- source: manual"),
            ("- forrás: generált", "- source: generated"), ("- beépített: igen", "- builtin: yes"))


def default_tools_note(lang: str) -> str:
    """The default note in the vault's language: in English, English header and field names, same entries."""
    if lang != "en":
        return DEFAULT_TOOLS_NOTE
    entries = DEFAULT_TOOLS_NOTE[DEFAULT_TOOLS_NOTE.index("\n## "):]
    lines = []
    for ln in entries.split("\n"):
        for hu, en in _EN_KEYS:
            if ln.startswith(hu):
                ln = en + ln[len(hu):]
                break
        lines.append(ln)
    return _EN_HEAD.rstrip("\n") + "\n" + "\n".join(lines)
