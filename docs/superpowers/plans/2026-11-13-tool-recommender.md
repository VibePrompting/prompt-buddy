# Skill-, agent- és parancsajánló – megvalósítási terv

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gépelés közben, API-költség nélkül ajánlani a prompthoz illő telepített skillt, agentet vagy parancsot, Tab-bal a cél-felületnek megfelelő formában beilleszthetően.

**Architecture:** Három új, Qt-mentes modul: `tools_catalog.py` (mi van telepítve), `tools_default.py` (a vault-jegyzet alaptartalma), `recommender.py` (egyezés + beillesztendő szöveg). A `vault.py` olvassa/bővíti a `Skill-ajánló.md` jegyzetet, az `app.py` megjeleníti és Tab-ra beilleszti, az `analyzer.py` a kapcsolható C) kulcsszó-generálást adja.

**Tech Stack:** Python 3.14, PySide6, anthropic SDK; új csomag nincs.

**Spec:** `docs/superpowers/specs/2026-11-13-tool-recommender-design.md`

## Global Constraints

- Gépelés közben nincs API-hívás; az ajánlás helyben, ms alatt.
- Windows, rendszergazdai jog nélkül; Python: `%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe`.
- A vaultból csak a `50 Prompt Buddy/` mappába ír; meglévő bejegyzést soha nem ír felül (csak hozzáfűz).
- Beállítások: `recommend_tools` alapból `True`, `recommend_auto_keywords` alapból `False`.
- C) modell: `claude-haiku-5-5`, low effort; hívástípus a naplóban: `keywords`; csak API módban, soha nem gépelés közben; egy indításkor legfeljebb 20 elem.
- Feliratok kétnyelvűek (`i18n._S`, angol az elsődleges közönség).
- Tesztek a meglévő stílusban: önálló szkript `tests/test_*.py`, `check()` + `MINDEN OK`, kilépési kód 0/1; futtatás `python tests/<név>.py`.
- Minimális, stíluskövető változtatás; a teljes tesztkészlet zöld marad.

## Review Focus

- Sérült vagy hiányzó `installed_plugins.json` / `settings.json` / SKILL.md frontmatter → az ajánló csendben a többi elemmel működik, nem száll el (Task 2 teszt).
- A felhasználó kézzel szerkesztett jegyzete hibás sorokat tartalmaz (kulcs nélkül, üres kulcsszó) → a többi bejegyzés betöltődik (Task 3 teszt).
- Rövid vagy általános prompt („szia”, „köszi”) → nincs ajánlás (Task 4 teszt).
- A prompt már `/`-rel kezdődik, vagy az elemet ennél a promptnál elvetette → nincs ajánlás (Task 4 teszt).
- Ghost vagy kék javaslat látszik → a Tab azt fogadja el, nem az ajánlót (Task 5 teszt).

---

### Task 1: Kézi próba – a beillesztési forma működik-e a Claude Code-ban

**Files:** nincs.

- [ ] **Step 1:** A felhasználó a VS Code Claude Code mezőjébe beírja: `/superpowers:brainstorming teszt: egy kis ötlet` és `/anthropic-skills:docx teszt`, majd elküldi.
- [ ] **Step 2:** Elvárt: mindkettő elindítja a skillt (a válasz elején „Launching skill”). Ha nem: a 4. task `insert_text` formáját a megfigyelt működő alakra kell igazítani, és ezt a specben rögzíteni.

### Task 2: Telepített elemek felderítése

**Files:**
- Create: `tools_catalog.py`
- Test: `tests/test_tools_catalog.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class Tool:
      id: str            # "superpowers:brainstorming", "anthropic-skills:docx", "frontend-design:frontend-design", saját: "név"
      kind: str          # "skill" | "command" | "agent"
      name: str          # rövid név: "brainstorming", "docx"
      description: str
      surfaces: frozenset[str]   # {"claude-code"} vagy {"claude-code", "claude-ai"}
  def discover(home: Path) -> list[Tool]
  def cached(home: Path | None = None, max_age: float = 60.0) -> list[Tool]   # home=None → Path.home()
  ```

- [ ] **Step 1: Write the failing test** – ideiglenes `home` mappa fixture-rel:
  - `installed_plugins.json` két pluginnal (`superpowers@x` installPath → `.../7.0.2`, `old@x`), `settings.json` `enabledPlugins` csak `superpowers@x: true`; a cache-ben egy régi `7.0.0` mappa is van ugyanazzal a skillel.
  - `test_plugin_skills`: `"superpowers:brainstorming"` szerepel pontosan egyszer, `kind == "skill"`, `surfaces == {"claude-code"}`; az `old@x` elemei és a 7.0.0 nem szerepelnek.
  - `test_plugin_commands_agents`: `<installPath>/commands/x.md` → `Tool(id="superpowers:x", kind="command")`, `agents/y.md` → `kind="agent"`.
  - `test_user_items`: `~/.claude/skills/sajat/SKILL.md` → `id == "sajat"`; `~/.claude/commands/c.md`, `~/.claude/agents/a.md` is felismerve; a `synced` mappa itt nem.
  - `test_synced_dedup`: három `synced/<uuid>/docx/SKILL.md` → egy `Tool(id="anthropic-skills:docx", name="docx", surfaces={"claude-code","claude-ai"})`.
  - `test_frontmatter`: a `name`/`description` idézőjeles és idézőjel nélküli alakja is beolvasva; frontmatter nélküli fájl → a mappanév a név, a leírás üres.
  - `test_broken_files`: hibás JSON a `installed_plugins.json`-ban → a saját és szinkronizált elemek megvannak, kivétel nincs; olvashatatlan SKILL.md kimarad.
- [ ] **Step 2:** `python tests/test_tools_catalog.py` → HIBA (`ModuleNotFoundError: tools_catalog`).
- [ ] **Step 3:** `tools_catalog.py` megírása. Frontmatter: az első `---` … `---` blokk `kulcs: érték` sorai, az érték körüli `"` levágva (YAML-csomag nélkül). Plugin-név: az `installed_plugins.json` kulcsának `@` előtti része. A `cached` modulszintű `(időbélyeg, lista)` párral.
- [ ] **Step 4:** `python tests/test_tools_catalog.py` → `MINDEN OK`.
- [ ] **Step 5:** Commit: `git add tools_catalog.py tests/test_tools_catalog.py` → „Ajánló: telepített skillek, parancsok, agentek felderítése”.

### Task 3: A `Skill-ajánló.md` jegyzet (B)

**Files:**
- Create: `tools_default.py` (`DEFAULT_TOOLS_NOTE: str`)
- Modify: `vault.py` (`ensure`, új `ToolNote`, `load_tool_notes`, `append_tool_notes`)
- Test: `tests/test_tool_notes.py`

**Interfaces:**
- Produces (a `vault.py`-ban):
  ```python
  TOOLS_NOTE = "Skill-ajánló.md"
  @dataclass
  class ToolNote:
      id: str
      kind: str = "skill"              # "típus"
      surfaces: frozenset[str] = frozenset({"claude-code"})   # "felület": claude-code | claude-ai | mind
      when_hu: str = ""                # "mikor"
      when_en: str = ""                # "when"
      keywords: list[str] = field(default_factory=list)       # "kulcsszavak", ";"-vel
      source: str = "kézi"             # "forrás": kézi | generált
      builtin: bool = False            # "beépített: igen" – nincs a lemezen, mindig ajánlható
  def load_tool_notes(vault_path: str) -> dict[str, ToolNote]
  def append_tool_notes(vault_path: str, notes: list[ToolNote]) -> None
  ```
- Jegyzetformátum (a Kérdésbankéval egyező: `## id`, alatta `- kulcs: érték`):
  ```
  ## superpowers:brainstorming
  - típus: skill
  - felület: claude-code
  - mikor: Új funkció, terv vagy ötlet kidolgozása előtt, amíg a cél még nem tiszta.
  - when: Before building a feature or plan, while the goal is still unclear.
  - kulcsszavak: terv; ötlet; tervezés; új funkció; kitalál; brainstorm; design; idea
  - forrás: kézi
  ```

- [ ] **Step 1: Write the failing test:**
  - `test_ensure_creates_note`: `vault.ensure(tmp)` után a `50 Prompt Buddy/Skill-ajánló.md` létezik; meglévő fájlt nem ír felül (előre írt tartalom megmarad).
  - `test_parse`: a fenti mintából `ToolNote(id="superpowers:brainstorming", kind="skill", surfaces={"claude-code"}, keywords=["terv", "ötlet", ...], source="kézi")`; `felület: mind` → `{"claude-code","claude-ai"}`; `beépített: igen` → `builtin=True`.
  - `test_bad_lines`: kulcs nélküli sor, ismeretlen kulcs, üres `kulcsszavak:` → a bejegyzés és a többi betöltődik, kivétel nincs.
  - `test_append`: `append_tool_notes` két új bejegyzést fűz a végére `forrás: generált`-tal; a meglévő bájtok változatlanok; a visszaolvasás mindkettőt adja; már meglévő `id`-t nem ír újra.
  - `test_default_note_complete`: a `DEFAULT_TOOLS_NOTE` minden bejegyzésének van `mikor`, `when` és legalább 4 kulcsszava, köztük magyar és angol is; tartalmazza a 15 superpowers-skillt (`superpowers:brainstorming` … `superpowers:writing-skills`), a `frontend-design:frontend-design`-t, a 18 `anthropic-skills:*` skillt (`felület: mind`), és a beépítetteket `beépített: igen`-nel: `code-review`, `simplify`, `security-review`, `init`, `loop`, `schedule`, `claude-api`, `run`, `fewer-permission-prompts`, `update-config` (command, claude-code), `Explore`, `Plan`, `general-purpose` (agent, claude-code).
- [ ] **Step 2:** `python tests/test_tool_notes.py` → HIBA.
- [ ] **Step 3:** `tools_default.py`: a jegyzet frontmatterrel (`tags`, `created: {date}`, `felelos`, `aliases`, `tipus: utmutato`, `status: aktiv`) és egy rövid bevezetővel (mire való, hogyan szerkeszthető, mit jelent a `forrás`), majd a bejegyzések. A „mikor/when” és a kulcsszavak a skillek SKILL.md leírásából, kézzel megfogalmazva. `vault.ensure` a meglévő ciklusban ezt is létrehozza. A parser a `load_bank` mintáját követi.
- [ ] **Step 4:** `python tests/test_tool_notes.py` → `MINDEN OK`.
- [ ] **Step 5:** Commit → „Ajánló: Skill-ajánló.md kulcsszó-jegyzet a vaultban”.

### Task 4: Egyezés és beillesztendő szöveg

**Files:**
- Create: `recommender.py`
- Test: `tests/test_recommender.py`

**Interfaces:**
- Consumes: `tools_catalog.Tool`, `vault.ToolNote`, `relevance.terms`, `relevance.stem`, `lang.detect`.
- Produces:
  ```python
  @dataclass(frozen=True)
  class Recommendation:
      id: str
      kind: str
      label: str         # amit a sor mutat: "/superpowers:brainstorming", "Explore agent", "docx skill"
      why: str           # a when_hu / when_en a felület nyelve szerint (i18n.current()), üresen a leírás első mondata
  REC_MIN_SCORE = 2.0
  def surface_of(target: str) -> str     # "Claude Code (VS Code)" → "claude-code"; "Claude desktop", "claude.ai" → "claude-ai"; más/üres → ""
  def candidates(tools: list[Tool], notes: dict[str, ToolNote]) -> list[tuple[Tool | None, ToolNote | None]]
  def recommend(prompt: str, cands, surface: str, skip: set[str]) -> Recommendation | None
  def insert_text(prompt: str, rec: Recommendation, surface: str, language: str) -> str
  ```
- Pontozás (a teszt ezt rögzíti): a prompt tövei = `relevance.terms(prompt)` kulcsai. Egy kulcsszó (több szavas is) talál, ha minden töve benne van; találatonként 1 pont. A leírás szavai (`description`) találatonként 0,25 pont, összesen legfeljebb 1. Ajánlás csak ha a legjobb ≥ `REC_MIN_SCORE` **és** legalább egy kulcsszó talált; holtversenynél a jegyzetbeli sorrend dönt. Jelölt: felfedezett elem (jegyzettel vagy anélkül) vagy `builtin` jegyzet; felfedezetlen, nem beépített jegyzet kimarad. Csak az az elem, amelyiknek `surfaces`-ében benne van a `surface`.

- [ ] **Step 1: Write the failing test** (kis kézi jegyzet- és eszközlistával, nem a teljes alapjegyzettel; egy külön blokk a `DEFAULT_TOOLS_NOTE`-tal):
  - `test_surface_of`: a három célnév és az üres string a fenti leképezéssel.
  - `test_match_hu_en`: „Szeretnék egy új funkciót tervezni, van egy ötletem” → `id == "superpowers:brainstorming"`; „I have an idea for a new feature, let's design it” → ugyanaz.
  - `test_no_noise`: „szia”, „köszi, ez jó lett”, „Írj egy e-mailt a kollégámnak a holnapi meetingről” → `None` (az alapjegyzettel is).
  - `test_skip_and_slash`: `skip={"superpowers:brainstorming"}` → nem az; `/superpowers:writing-plans ...` kezdetű prompt → `None`.
  - `test_surface_filter`: `surface="claude-ai"` mellett plugin-skill nem jöhet; `anthropic-skills:docx` igen („Készíts egy Word dokumentumot a jelentésből”); `surface=""` → `None`.
  - `test_uninstalled_note_skipped`: jegyzetben szerepel, nincs felfedezve, nem beépített → soha.
  - `test_default_note_examples` (alapjegyzettel): „Hibát kell keresnem, a teszt elbukik” → `superpowers:systematic-debugging`; „Nézd át a kódot a merge előtt” → `code-review` vagy `superpowers:requesting-code-review`; „Keresd meg a projektben, hol van a beállítás betöltése” → `Explore`.
  - `test_insert_text`:
    - claude-code, skill: `insert_text("terv X", rec, "claude-code", "hu") == "/superpowers:brainstorming terv X"`
    - claude-code, agent: `"Használd az Explore agentet. Keresd meg..."` (hu); `"Use the Explore agent. Find..."` (en); névelő: magánhangzóval kezdődő névnél „az”, különben „a”.
    - claude-ai, skill: `"Használd a docx skillt. Készíts..."` (hu), `"Use the docx skill. Make..."` (en), `language=""` → angol.
- [ ] **Step 2:** `python tests/test_recommender.py` → HIBA.
- [ ] **Step 3:** `recommender.py` megírása a fenti pontozással. A kulcsszavak tövesítése a jelöltlista építésekor egyszer (nem promptonként).
- [ ] **Step 4:** `python tests/test_recommender.py` → `MINDEN OK`; ha egy alapjegyzetes példa nem talál, a `tools_default.py` kulcsszavait kell bővíteni, nem a küszöböt lazítani.
- [ ] **Step 5:** Commit → „Ajánló: egyezés és felületfüggő beillesztés”.

### Task 5: Megjelenítés, Tab, beállítás

**Files:**
- Modify: `app.py` (panel: `_on_text`/`_scores_done` utáni frissítés, `eventFilter` Tab-ág, új `_refresh_rec`, `_accept_rec`, `_reject_rec`; `SettingsDialog`: új `self.recommend` kapcsoló a `self.spelling` mintájára), `config.py` (`DEFAULTS`), `i18n.py` (`_S`)
- Test: `tests/test_tool_rec_ui.py`

**Interfaces:**
- Consumes: `recommender.surface_of/candidates/recommend/insert_text`, `tools_catalog.cached`, `vault.load_tool_notes`.
- Produces: `Panel._rec: Recommendation | None`, `Panel._rec_skip: set[str]` (új promptnál – üres szöveg, küldés – ürül), `Panel.rec_line: QLabel` (`objectName="toolRec"`, `active` property `True`, ha a Tab épp az ajánlót fogadná el).
- i18n kulcsok: `rec_line` („💡 {label} – {why}  ·  Tab: beilleszt · Shift+Tab: elvet” / „💡 {label} – {why}  ·  Tab: insert · Shift+Tab: dismiss”), `s_recommend` („Skill-ajánló” / „Skill suggestions”), `s_recommend_tip`.

- [ ] **Step 1: Write the failing test** (offscreen Qt, a meglévő `test_fix_suggestions` / `test_guided_card` panel-felépítését követve; a katalógus és a jegyzet monkeypatch-csel):
  - `test_shows_on_claude_code`: target `"Claude Code (VS Code)"`, a szöveg „Szeretnék egy új funkciót tervezni, van egy ötletem” → a rövid szünet utáni frissítés után `rec_line` látszik, a szövegében `/superpowers:brainstorming`.
  - `test_tab_inserts`: nincs ghost és kék javaslat → Tab után a szöveg `/superpowers:brainstorming ` kezdetű, `rec_line` rejtett, `_deep_text` (ha volt) is ugyanezzel az előtaggal bővült (nincs érdemi változás → nincs drága kör).
  - `test_tab_priority`: ha ghost látszik, a Tab a ghostot fogadja el; ha van kék javaslat, azt; az ajánló marad. Ilyenkor `rec_line.property("active") is False`.
  - `test_shift_tab_dismisses`: Shift+Tab → `rec_line` rejtett, ugyanannál a promptnál nem jön vissza; a szöveg törlése után újra jöhet.
  - `test_claude_ai_sentence`: target `"claude.ai"`, „Készíts egy Word dokumentumot a jelentésből” → Tab után a szöveg `"Használd a docx skillt. "` kezdetű.
  - `test_setting_off`: `recommend_tools=False` → soha nem látszik; a `SettingsDialog`-ban a kapcsoló a mentett értéket mutatja, mentéskor `cfg["recommend_tools"]` frissül.
  - `test_offline_works`: `mode="offline"` mellett is megjelenik.
- [ ] **Step 2:** `python tests/test_tool_rec_ui.py` → HIBA.
- [ ] **Step 3:** Megvalósítás. A frissítés helye: a `_start_analysis` (rövid szünet) elején, szinkron, helyben. Tab-ág az `eventFilter`-ben a `self._edits` ág **után**; Backtab ugyanígy. A beillesztés `QTextCursor`-ral a dokumentum elejére (Ctrl+Z visszavonja), utána `if self._deep_text: self._deep_text = insert_text(self._deep_text, ...)` a `_accept_edit` mintájára. A sor stílusa a meglévő témák színeiből (`theme.current()`), a kék javaslatokétól eltérő árnyalattal.
- [ ] **Step 4:** `python tests/test_tool_rec_ui.py` → `MINDEN OK`, majd a teljes készlet: `for f in tests/test_*.py; do python "$f"; done` → mind 0.
- [ ] **Step 5:** Commit → „Ajánló: megjelenítés, Tab/Shift+Tab, beállítás”.

### Task 6: C) Automatikus kulcsszavak (kapcsolható)

**Files:**
- Modify: `analyzer.py` (új `tool_keywords`), `usage.py` (`KINDS` + `"keywords"`), `app.py` (indításkori háttérfeladat, `SettingsDialog`: `self.auto_keywords` kapcsoló), `config.py`, `i18n.py`
- Test: `tests/test_tool_keywords.py`

**Interfaces:**
- Consumes: `tools_catalog.cached`, `vault.load_tool_notes`, `vault.append_tool_notes`, `vault.ToolNote`.
- Produces:
  ```python
  KEYWORDS_MODEL = "claude-haiku-5-5"
  def tool_keywords(tool: Tool, cfg: dict) -> ToolNote   # source="generált"; hibánál AnalysisError
  def missing_tools(tools: list[Tool], notes: dict[str, ToolNote], limit: int = 20) -> list[Tool]
  ```
  Eltérés a spectől (a tervező döntése): a generált bejegyzést sem frissíti újra, csak a hiányzót pótolja; a felhasználó szabadon átírhatja.
  `tool_keywords`: `_ask_full(KEYWORDS_MODEL, KEYWORDS_SYSTEM, user, 400, KEYWORDS_SCHEMA, "low", kind="keywords")`; a `user` csak `id`, `kind`, `description` (a felhasználó promptja soha). Séma: `{"mikor": str, "when": str, "kulcsszavak": [str] (6–12, magyar és angol vegyesen)}`. `surfaces` a `Tool`-ból.
- i18n: `s_auto_keywords` („Automatikus kulcsszavak új skillekhez” / „Auto keywords for new skills”), `s_auto_keywords_tip` (benne: „Új skillnél egyszer a Claude Haiku 5.5-öt hívja (kb. 0,001 $ elemenként).”).

- [ ] **Step 1: Write the failing test** (hamis klienssel, ideiglenes vault- és naplómappával):
  - `test_request_shape`: a kérés modellje `claude-haiku-5-5`, `effort == "low"`, a `user` tartalmazza a leírást; egy hívás a költségnaplóban `kind == "keywords"`.
  - `test_result`: a hamis JSON-ból `ToolNote(source="generált", keywords=[...], when_hu=..., when_en=...)`.
  - `test_missing_and_limit`: 25 jegyzet nélküli elemből `missing_tools(..., limit=20)` 20-at ad; a jegyzetben szereplők kimaradnak.
  - `test_background_gate` (panel-szinten): `recommend_auto_keywords=False` vagy `mode="offline"` → a hamis kliens nem kap hívást; `True` + `api` → az új elem bekerül a jegyzetbe `forrás: generált`-tal, a meglévő bejegyzések változatlanok; hiba (`AnalysisError`) esetén nincs kivétel, a jegyzet változatlan.
  - `test_setting_default_off`: `config.DEFAULTS["recommend_auto_keywords"] is False`; a beállítás-ablakban a kapcsoló menthető.
- [ ] **Step 2:** `python tests/test_tool_keywords.py` → HIBA.
- [ ] **Step 3:** Megvalósítás; az indításkori futtatás a meglévő `Worker` háttérszálon, a panel első megjelenésekor egyszer.
- [ ] **Step 4:** `python tests/test_tool_keywords.py` → `MINDEN OK`, majd a teljes készlet zöld.
- [ ] **Step 5:** Commit → „Ajánló: kapcsolható automatikus kulcsszavak új skillekhez (Haiku 5.5)”.

### Task 7: Lezárás

**Files:** vault MOC (`50 Prompt Buddy/Prompt Buddy.md`), spec (állapot: kész)

- [ ] **Step 1:** Kódellenőrzés a teljes ágra (superpowers:requesting-code-review); a talált hibák javítása tesztekkel.
- [ ] **Step 2:** A teljes tesztkészlet: minden szkript 0-val tér vissza; a szám (szkript, ellenőrzés) a naplóba.
- [ ] **Step 3:** Élő próba a felhasználóval: Prompt Buddy újraindítása, három prompt a VS Code-ban (brainstorming, debugging, code-review) és egy a claude.ai-on; Tab, Shift+Tab, a ⚙ kapcsolók.
- [ ] **Step 4:** Vault MOC: Állapot tábla és Döntésnapló-bejegyzés (mi készült, commitok, tesztszám, nyitott pontok). Commit a spec állapotával.
