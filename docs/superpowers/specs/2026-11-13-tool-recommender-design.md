# Skill-, agent- és parancsajánló – terv (2026-11-13)

Állapot: tervezet, jóváhagyásra vár. Ág: `feature/tool-recommender` (a `feature/fewer-reanalysis`-ra épül).

## Cél és indok

A felhasználónak sok skillje, agentje és parancsa van, de nehéz fejben tartani, melyik mit
csinál, mikor és hogyan érdemes használni, ezért kihasználatlanok. A Prompt Buddy gépelés
közben ajánlja azt, amelyik a készülő prompthoz illik, egy sorban megmondja, mit csinál és miért
illik ide, és a kék javaslatokhoz hasonlóan **Tab-bal elfogadható**: ilyenkor a megfelelő
formátumban beteszi a promptba, hogy a cél-felület (főleg a Claude Code) felismerje és használja.

Siker: a felhasználó a szokásos munkájában rendszeresen kap releváns ajánlást, és többet használ a
skilljeiből; a téves ajánlás ritka, és egy Shift+Tab eltünteti.

## Célok

- Helyi, gépelés közben **API-költség nélküli** ajánlás (a mentett promptok relevanciájához
  hasonlóan, ms alatt).
- Egyszerre **legfeljebb egy** ajánlás, rövid magyarázattal (mit csinál, miért most).
- Ctrl+Space = elfogad, Ctrl+Shift+Space = elvet (eredetileg Tab / Shift+Tab, lásd 4. pont; az elvetett elemet ennél a promptnál többet nem ajánlja).
- Felület szerinti beillesztés:
  - **Claude Code (VS Code)**, skill és parancs: `/név` a prompt **elejére** (plugin-skillnél
    `/plugin:skill`, a claude.ai-ról szinkronizált skillnél `/anthropic-skills:név`), utána szóköz
    és a meglévő szöveg.
  - **Claude Code**, agent (beépített: Explore, Plan, general-purpose): kérő mondat az elejére
    („Használd az Explore agentet: …” / „Use the Explore agent: …”).
  - **Claude desktop, claude.ai**: kérő mondat az elejére a prompt nyelvén
    („Használd a docx skillt.” / „Use the docx skill.”). Itt csak a claude.ai-on elérhető elemek
    jöhetnek szóba (a szinkronizált skillek), a plugin-skillek és a Claude Code-parancsok nem.
- Kétnyelvű egyezés: magyar prompt is találjon angol leírású skillt.
- **B) Szerkeszthető kulcsszó-jegyzet** a vaultban, a most telepített elemekre előre kitöltve.
- **C) Kapcsolható automatikus kulcsszó-generálás** (beállítás, alapból **ki**): új, jegyzet
  nélküli elemhez a Haiku 5.5 egyszer magyar és angol kulcsszavakat és egy „mikor” mondatot ír,
  és a jegyzetbe menti.

## Nem célok

- Nem tanul az elfogadásokból/elvetésekből (később, ha kell).
- Nem indít semmit, csak szöveget illeszt be; nem ellenőrzi, hogy a cél-felület tényleg lefuttatta.
- Nem ajánl több elemet egyszerre, nem mutat listát (a jegyzet a „puska”).

## Anti-célok (hiba, még ha technikailag működik is)

- Zajos, gyakori, téves ajánlás, ami miatt a felhasználó kikapcsolja.
- A Tab nem azt illeszti be, amire számít (pl. a szövegjóslás helyett ajánlást fogad el).
- Gépelés közbeni API-hívás vagy érezhető lassulás.
- Olyan elem ajánlása, ami az adott felületen nem indítható (régi plugin-verzió, kikapcsolt
  plugin, Claude Code-parancs a claude.ai-on).

## Megközelítések

- **A) Csak gépi:** a leírásokból kulcsszavak + beépített magyar–angol szótár. Nincs karbantartás,
  de gyengébb találat.
- **B) Gépi + szerkeszthető kulcsszó-jegyzet** – **választott** (a felhasználó döntése):
  pontosabb, és a jegyzet egyben puska.
- **C) Egyszeri Haiku-generálás új elemhez:** a felhasználó kérésére **B-re építve**, a
  beállításokban ki/be kapcsolható funkcióként.

## Rész-terv

### 1. Felderítés (`tools_catalog.py`, új)
- Plugin-skillek: `~/.claude/plugins/installed_plugins.json` (az aktuális `installPath`) és a
  `~/.claude/settings.json` `enabledPlugins` (csak a bekapcsoltak) → `<installPath>/skills/*/SKILL.md`,
  `<installPath>/commands/*.md`, `<installPath>/agents/*.md`. Név: `plugin:skill`.
- Saját elemek: `~/.claude/skills/*/SKILL.md` (a `synced` kivételével), `~/.claude/commands/*.md`,
  `~/.claude/agents/*.md`.
- Szinkronizált claude.ai-skillek: `~/.claude/skills/synced/*/<név>/SKILL.md`, név szerint egyszer
  (a mappák ugyanazt a 18 skillt tartalmazzák). Claude Code-ban `anthropic-skills:<név>`.
- Beépített Claude Code-parancsok és -agentek: nincsenek a lemezen, a jegyzetben kézzel felvéve.
- A frontmatterből `name` és `description`. Hibás/olvashatatlan fájl kimarad (a többi működik).
- Mostani állapot (2026-11-13): 15 superpowers-skill (7.0.2), 1 frontend-design, 18 claude.ai-skill,
  saját command/agent nincs.
- Gyorsítótár: a felderítés induláskor és legfeljebb percenként egyszer fut, nem leütésenként.

### 2. Kulcsszó-jegyzet (vault, B)
- Fájl: `50 Prompt Buddy/Skill-ajánló.md`, a Kérdésbank formátumában:
  ```
  ## superpowers:brainstorming
  - típus: skill
  - felület: claude-code
  - mikor: Új funkció, terv vagy ötlet kidolgozása előtt, amíg a cél még nem tiszta.
  - when: Before building a feature or plan, while the goal is still unclear.
  - kulcsszavak: terv; ötlet; tervezés; új funkció; kitalál; brainstorm; design; idea
  - forrás: kézi
  ```
  `felület`: `claude-code` | `claude-ai` | `mind`. `forrás`: `kézi` | `generált`.
- A most telepített elemekhez és a fontosabb beépítettekhez az első változatot fejlesztéskor
  írjuk meg (API-költség nélkül). A felhasználó szerkesztheti; a Prompt Buddy a `kézi` sorokat
  soha nem írja felül.
- A jegyzet hiányzó elemeinél a leírás angol szavai a tartalék (A).

### 3. Egyezés (`relevance.py` újrahasznosítva)
- Minden elemhez egy „dokumentum”: név + leírás + `mikor`/`when` + kulcsszavak; a meglévő
  `relevance.terms`/`stem` (ékezet nélkül, tövezve, töltelékszó nélkül).
- A pontszám a meglévő lefedettségi logikából, de **szigorúbb küszöbbel** és legalább egy
  **kulcsszó-egyezéssel** (a leírás puszta szavai nem elegendők), hogy kevés legyen a téves ajánlás.
  A küszöb a tesztpéldákon hangolandó.
- Csak a cél-felületen indítható elemek; ha a prompt már `/`-rel kezdődik, nincs ajánlás.
- A számítás a meglévő rövid szünet (1 mp, pontozás) után fut, helyben.

### 4. Megjelenítés és billentyű
- Egy sor a szövegmező alatt (a kék javaslatok stílusában, de külön színnel), pl.:
  `💡 /superpowers:brainstorming – Új funkció tervezése előtt. Ctrl+Space: beilleszt · Ctrl+Shift+Space: elvet`
- **Módosítás (2026-11-13, élő próba után):** az ajánlónak saját gombja van: **Ctrl+Space** elfogad,
  **Ctrl+Shift+Space** elvet, minden témában és minden más javaslat mellett. A Tab-sorrend
  (irányított kártya → szövegjóslás → kék javaslat) az ajánlót már nem érinti. Ok: az irányított
  témákban (pl. talking_ghost) a kártya minden Tabot elnyelt, így az ajánlás nem volt elfogadható;
  a felhasználó szerint a Tabon amúgy is túl sok funkció van.
- Elfogadáskor a beillesztés a 2. pont felület-szabályai szerint; a kurzor a prompt végén marad.

### 5. Beállítások (⚙)
- `recommend_tools` (alapból **be**): az ajánló be/ki.
- `recommend_auto_keywords` (alapból **ki**): C) automatikus kulcsszó-generálás új elemekhez.
  A súgóban: „Új skillnél egyszer a Claude Haiku 5.5-öt hívja (kb. 0,001 $ elemenként).”
- Kétnyelvű feliratok az `i18n`-ben (angol az elsődleges).

### 6. Automatikus kulcsszavak (C)
- Csak ha be van kapcsolva és API mód van; induláskor / felderítéskor, háttérszálon, **soha nem
  gépelés közben**.
- Új (a jegyzetben nem szereplő) elemenként egy Haiku 5.5 hívás, strukturált kimenettel
  (`mikor`, `when`, `kulcsszavak`), low effort, kis `max_tokens`. A bemenet csak a név és a leírás
  (a felhasználó promptja nem).
- Eredmény a jegyzet végére `forrás: generált` jelöléssel; a felhasználó átírhatja (`kézi`-re
  állítva többet nem frissül).
- A költségnaplóban új hívástípus: `keywords`. Hiba esetén csendben kimarad, a következő
  indításkor újrapróbálja.

## Korlátok

- Windows, rendszergazdai jog nélkül; Python 3.14, PySide6; új csomag nélkül.
- A vaultból csak a `50 Prompt Buddy/` mappát írja.
- A gépelés nem lassulhat (az ajánlás ms alatt).
- Minimális, stíluskövető változtatás; TDD; a meglévő tesztek zöldek maradnak.

## Ellenőrizendő a megvalósítás előtt

- A Claude Code VS Code-bővítményben a `/plugin:skill` és az `/anthropic-skills:név` forma a prompt
  elején, szöveggel utána, valóban elindítja-e a skillt (egy kézi próba a felhasználóval).

## A tervező döntései (a felhasználó ellenőrizheti)

- A kérő mondat nyelve a prompt felismert nyelve; ha bizonytalan, angol (angol az elsődleges).
- Az elfogadott ajánlás beillesztése nem számít érdemi változásnak, nem indít drága újraelemzést
  (mint az elfogadott kék javaslat).
- Az ajánló offline módban is működik (nincs API-hívás); a C) csak API módban fut.

## A megvalósítóra bízva

- Az ajánló sor pontos színe és elhelyezése (a meglévő témákhoz illesztve).
- A küszöb pontos értéke (tesztpéldák alapján).
- A modulok pontos függvénynevei.
