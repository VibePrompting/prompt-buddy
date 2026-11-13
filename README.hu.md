# Prompt Buddy

[English](README.md) · **Magyar**

Személyes prompt-segéd Windowsra. A Claude beviteli mezője fölé illeszkedik, és gépelés közben segít
jobb promptot írni: pontozza a promptot, tisztázó kérdéseket tesz fel, célzott javításokat javasol,
befejezi a mondatot, és ajánlja a telepített Claude Code skilleket, agenteket és parancsokat.
Magyarul és angolul is működik.

A Prompt Buddy a Claude alkalmazásokat **nem módosítja**. Egy saját, átlátszó panelt tesz a Claude
beviteli doboza fölé, és a kész promptot onnan illeszti be.

> **Állapot:** személyes projekt, aktív fejlesztés alatt. Csak Windowson és Python 3.14-en tesztelve.

---

## Tartalom

- [Hol működik](#hol-működik)
- [Funkciók](#funkciók)
- [Követelmények](#követelmények)
- [Telepítés](#telepítés)
- [Első indítás és beállítás](#első-indítás-és-beállítás)
- [Használat](#használat)
- [Gyorsbillentyűk](#gyorsbillentyűk)
- [Beállítások](#beállítások)
- [Az Obsidian-vault mappa](#az-obsidian-vault-mappa)
- [Adatkezelés és költség](#adatkezelés-és-költség)
- [Tesztek](#tesztek)
- [Ismert korlátok](#ismert-korlátok)
- [A projekt felépítése](#a-projekt-felépítése)
- [Licenc](#licenc)

---

## Hol működik

| Felület | Állapot |
|---|---|
| Claude asztali alkalmazás (Windows) | működik |
| Claude Code a VS Code-ban | működik |
| claude.ai böngészőben (Chrome, Edge, Firefox…) | működik, de kevésbé kipróbált |

A beviteli mezőt a Windows UI Automation segítségével követi. Ha a Claude ablaka mozog vagy
átméreteződik, a panel vele együtt mozog.

## Funkciók

### Pontozás
A gépelés rövid szünete után (alapból 1 mp) a prompt pontszámot kap 0–100 között, négy szempont
szerint: cél, kontextus, konkrétság és formátum. A pontozást a Claude Haiku végzi. Választhatóan a
TypeSafe **Jev** modell is pontozhat, vagy a kettő összevethető (lásd [Beállítások](#beállítások)).

### Tisztázó kérdések
A Prompt Buddy kérdéseket tesz fel arról, ami a promptból hiányzik (például: kinek szól, milyen
formátumban kéred, mi a határidő). A válaszok mondatként kerülnek a promptba. A kérdések lenyitható
sor mögött vannak, több válasz is kiválasztható. Ha a prompt vagy a kontextuskártyák már
megválaszolnak egy kérdést, az nem jelenik meg.

### Kék javaslatok (automatikus javítás)
A program célzott javításokat javasol: helyesírás, egyértelműség, konkrétság, formátum. A javasolt
részek kéken kiemelve jelennek meg, egy buborékkal, amely csak a változást mutatja.
**Tab** elfogadja, **Shift+Tab** elveti. Négy erősségi szint van (a ⚙ beállításokban), a
helyesírási javaslatok külön kikapcsolhatók. Kitalált adat helyett helyőrzőt javasol, például
`[nyelv és verzió]`.

### Prediktív szöveg (szellemszöveg)
Gépelés közben halvány szürke folytatás jelenik meg a kurzor után. **Tab** a következő szót fogadja
el, **két gyors Tab** a teljes javaslatot, **Ctrl+→** a következő szót. Két forrásból dolgozik:
a saját szókincsedből (helyben, ingyen, offline is) és választhatóan egy AI-mondatbefejezésből.

### Skill-, agent- és parancsajánló
Gépelés közben a mező alatt egy sor ajánl egy illő, **telepített** Claude Code skillt, agentet vagy
parancsot, egymondatos magyarázattal (például ötlet tervezésekor a brainstorming skillt, hibakeresésnél
a debugging skillt).

- **Ctrl+Space** beilleszti. Claude Code-ban `/azonosító` formában a prompt elejére, a claude.ai-on
  és az asztali appban egy kérő mondattal (például „Használd a docx skillt.”).
- **Ctrl+Shift+Space** elveti. Az elvetett elemet ennél a promptnál többet nem ajánlja.
- Helyben fut, **API-költség nélkül**. A kulcsszavak a vaultban, a `Skill-ajánló.md` jegyzetben
  szerkeszthetők.
- Választható: új skillhez a Claude Haiku 5.5 automatikusan kulcsszavakat ír (kb. 0,001 $ elemenként).

### Teljes átírás
Az **Átírás** gomb a válaszaid és a választott mód alapján teljesen újraírja a promptot. Az
eredmény diff nézetben jelenik meg, így látszik, mi változott. Ez a funkció csak gombnyomásra fut,
gépelés közben soha.

### Módok
Esetre szabott módok, mindegyik saját kérdezési és javítási szabályokkal:

| Mód | Mire való |
|---|---|
| 💻 Kódolás és automatizálás | programozás, szkriptek (Claude Code-ban ez az alapértelmezett) |
| 🎓 Iskola és egyetem | tanulás, beadandók |
| ✉️ Üzleti kommunikáció | levelek, üzenetek |
| 📊 Elemzés és döntés-előkészítés | összehasonlítás, ajánlás |
| 🗂️ Dokumentáció és tudásbázis | leírások, útmutatók |
| 🎨 Marketing és kreatív tartalom | szövegírás, kampány |
| 🔁 Loop engineer | hosszú, ismétlődő ágensfeladatok |
| Általános | minden más |

A módok a vaultban szerkeszthető jegyzetek (`Módok/` mappa). A program minden használatkor
újraolvassa őket. Felületenként megjegyzi, melyik módot használtad utoljára.

### Kontextuskártyák
A vault `Kontextus/` mappájában lévő jegyzeteket („Rólam”, „A Prompt Buddyról” és
projektenként egy kártya) a program a modellnek is átadja. Így a kérdések és javaslatok rólad és a
projektedről szólnak. A Claude asztali appban az aktív projektet a program felismeri, és a hozzá
tartozó kártyát használja.

### Mentett promptok
A **Mentett** fülön minden korábbi prompt megtalálható. A program relevancia szerint ajánl
közülük (legfeljebb 10-et), hogy egy jól bevált promptot újra tudj használni.

### Napló, visszajelzés és tanulás
- Minden munkamenet egy helyi naplóba kerül (`%APPDATA%\PromptBuddy\naplo\`).
- Küldés után a panel megkérdezi, milyen lett a Claude válasza (jó / közepes / újra kellett kérdeznem).
- A program a naplóból tanul: a gyakran elutasított javaslattípusokat ritkábban mutatja.
- Választhatóan minden prompt egy napi jegyzetbe is bekerül a vaultban (`Prompt-napló/`).
  A **#privát** vagy **#private** címkéjű prompt ide nem kerül be.
- Hetente összefoglaló készül a vaultba (`Heti összefoglaló/`), és a tálcamenüből is kérhető.

### Költségnapló
A ⚙ beállításokban látszik az utolsó 30 nap API-használata hívástípusonként: hívásszám, tokenek
és becsült költség. Promptszöveget a költségnapló nem tárol.

### Megjelenés
Hét panel-téma közül választhatsz: Hajnali üveg, Vajpapír, Sötétkék hajnali hangsúllyal, Eredeti
kék, Tiszta kártya, Hajnali keret, Beszélő szellem. Van sötét mód is. Az „irányított” témák
(Tiszta kártya, Hajnali keret, Beszélő szellem) lépésenként, egyenként mutatják a teendőt.

### Nyelvek
A felület nyelve angol vagy magyar. A kérdések, a javaslatok és az átírás mindig a **prompt
nyelvét** követik, amelyet a program automatikusan felismer (magyar, angol vagy vegyes).

### Offline mód
API-kulcs nélkül is használható: ilyenkor a kérdések a vault `Kérdésbank.md` jegyzetének
kulcsszavaiból jönnek, a szövegjóslás a helyi szókincsből. Az ajánló is működik offline.

---

## Követelmények

- **Windows 10 vagy 11.** A program a Windows UI Automationt használja, más rendszeren nem fut.
- **Python 3.14.** Ezen tesztelve; régebbi verziókon nincs kipróbálva.
- **Anthropic API-kulcs** az AI-funkciókhoz (pontozás, kérdések, javaslatok, átírás). Kulcs nélkül
  csak az offline mód működik. Kulcsot a <https://console.anthropic.com> oldalon lehet kérni.
- **Obsidian-vault mappa** (ajánlott). Egy sima mappa is jó, az Obsidian telepítése nem kötelező.
- Opcionális: TypeSafe API-kulcs a Jev pontozóhoz.

Rendszergazdai jog **nem kell**.

## Telepítés

Rövid útmutató PDF-ben: [docs/Telepitesi-utmutato.pdf](docs/Telepitesi-utmutato.pdf)
(angolul: [docs/Installation-Guide.pdf](docs/Installation-Guide.pdf)).

1. **Python telepítése.** Töltsd le a Python 3.14-et a <https://www.python.org/downloads/> oldalról.
   A telepítőben pipáld be az **„Add python.exe to PATH”** lehetőséget.
2. **A kód letöltése.** Vagy a GitHub-oldalon: **Code → Download ZIP**, majd csomagold ki; vagy
   git-tel:
   ```powershell
   git clone https://github.com/VibePrompting/prompt-buddy.git
   cd prompt-buddy
   ```
3. **Virtuális környezet (ajánlott) és a függőségek telepítése:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
   Ha a PowerShell nem engedi az `Activate.ps1` futtatását, előtte futtasd:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
4. **Indítás:**
   ```powershell
   python app.py
   ```
   Konzolablak nélkül: `pythonw app.py`. Hibakereséshez: `python app.py --debug`.

### Asztali parancsikon (opcionális)
Hozz létre egy parancsikont, amelynek célja:
```
"<projektmappa>\.venv\Scripts\pythonw.exe" "<projektmappa>\app.py"
```
Ikonnak a `prompt_buddy.ico` fájlt állíthatod be. A program egyszerre csak egy példányban fut, így
a dupla kattintás nem indít el egy második példányt.

## Első indítás és beállítás

1. Indítás után a tálcán (az óra mellett) megjelenik a Prompt Buddy ikonja.
2. Kattints rá jobb gombbal → **Beállítások**.
3. Add meg az **Anthropic API-kulcsot**. A kulcs a Windows Hitelesítőadat-kezelőjébe kerül, nem fájlba.
4. Add meg az **Obsidian vault mappát**. A program ebben létrehozza a `50 Prompt Buddy` mappát az
   alapjegyzetekkel; meglévő fájlt soha nem ír felül.
5. Válaszd ki a felület nyelvét, a témát és a többi beállítást, majd **Mentés**.

A beállítások a `%APPDATA%\PromptBuddy\config.json` fájlba kerülnek. Minden beállítás és
alapértéke megtalálható a [config.example.json](config.example.json) fájlban. Ezt nem kell
használnod, a program első induláskor magától létrehozza a sajátját.

## Használat

1. Nyisd meg a Claude asztali appot, a Claude Code-ot a VS Code-ban vagy a claude.ai-t.
2. A Claude beviteli mezője mellett megjelenik a Prompt Buddy kis **szellem** figurája. Kattints
   rá: megnyílik a panel, pontosan a Claude beviteli doboza fölött.
3. Írd be a promptot a panelbe. Rövid szünet után megjelenik:
   - a **pontszám** (jobb alul),
   - a **kérdések** (lenyitható sor),
   - a **kék javaslatok** és a **szellemszöveg**,
   - az **ajánló sor** a mező alatt, ha illik egy skill vagy parancs.
4. Fogadd el, amit szeretnél (Tab, Ctrl+Space), válaszolj a kérdésekre, vagy kérj **Átírást**.
5. **Ctrl+Enter** elküldi a promptot a Claude-nak. **Esc** csak beilleszti a Claude mezőjébe,
   elküldés nélkül.
6. A Claude válasza után a panel megkérdezi, milyen lett a válasz. A visszajelzésből tanul.

A tálcaikon menüje: **Beállítások**, **Heti összefoglaló (eddigi hét)**, **Kilépés**.

## Gyorsbillentyűk

| Billentyű | Mit csinál |
|---|---|
| Ctrl+Enter | a prompt elküldése a Claude-nak |
| Esc | beillesztés a Claude mezőjébe, küldés nélkül |
| Tab | szellemszöveg: a következő szó; ha nincs szellemszöveg: a kék javaslat elfogadása |
| Tab, Tab (gyorsan) | a teljes szellemszöveg elfogadása |
| Ctrl+→ | a szellemszöveg következő szava |
| Shift+Tab | a kék javaslat elvetése |
| Ctrl+Space | a skill-/parancsajánlás beillesztése |
| Ctrl+Shift+Space | a skill-/parancsajánlás elvetése |
| F5 | újraelemzés most (kérdések és javaslatok) |
| Alt+1…9 | irányított témában: válasz a kérdésre |
| Ctrl+Z | bármely elfogadott javaslat visszavonása |

## Beállítások

A ⚙ ablakban (vagy a `config.json` fájlban):

| Beállítás | `config.json` kulcs | Alapérték | Leírás |
|---|---|---|---|
| Mód | `mode` | `api` | `api`: Claude API; `offline`: AI nélkül, a Kérdésbankból |
| Anthropic API-kulcs | – | – | a Windows Hitelesítőadat-kezelőben |
| Pontozás szolgáltatója | `score_provider` | `haiku` | `haiku`, `jev` (hibánál Haiku) vagy `osszevetes` (a Haiku látszik, a Jev csak naplózódik) |
| TypeSafe (Jev) API-kulcs | – | – | a Windows Hitelesítőadat-kezelőben |
| Obsidian vault mappa | `vault_path` | `Dokumentumok\ObsidianVault` | ide kerül a `50 Prompt Buddy` mappa |
| Szerző | `author` | üres | a vault-jegyzetek `felelos:` sora; üresen kimarad (csak a `config.json`-ban) |
| Felület nyelve | `ui_lang` | `en` | `en` vagy `hu` |
| Megjelenés | `panel_theme` | `dawn_glass` | a hét téma egyike |
| Sötét mód | `dark_mode` | ki | |
| Javítás erőssége | `fix_level` | `2` | `0` ki … `4` átfogó (egész szám 0 és 4 között) |
| Helyesírási javaslatok | `fix_spelling` | be | |
| Javaslat-buborék | `suggest_bubble` | be | ki: csak kiemelés, a javaslat súgóként |
| Prediktív szöveg | `complete_mode` | `ai` | `off`, `local` (ingyenes, offline) vagy `ai` (helyi + AI) |
| Skill-ajánló | `recommend_tools` | be | |
| Automatikus kulcsszavak új skillekhez | `recommend_auto_keywords` | ki | Haiku 5.5, kb. 0,001 $ elemenként |
| Prompt-napló a vaultba | `vault_log` | be | |
| Gépelési szünet | `pause_ms` | `1000` | ennyi ms szünet után indul a pontozás |
| Legrövidebb elemzett prompt | `min_chars` | `20` | karakter |
| Modellek | `analyze_model`, `questions_model`, `rewrite_model`, `complete_model` | Haiku 4.5 / Haiku 5.5 / Sonnet 5.5 / Haiku 4.5 | |

## Az Obsidian-vault mappa

A program **csak** a saját mappáját olvassa és írja a vaultban. Új vaultban ez a felület nyelvén
jön létre: magyar felületnél `50 Prompt Buddy/` magyar nevekkel és magyar kezdő jegyzetekkel,
angol felületnél `Prompt Buddy/` angol nevekkel. Meglévő mappát mindig változatlanul használ
(ha mindkettő létezik, a magyart); semmit nem nevez át és nem ír felül. A jegyzetekben magyar és
angol mezőnevek is használhatók. A magyar elrendezés:

| Jegyzet vagy mappa | Tartalom |
|---|---|
| `Kérdésbank.md` | offline kérdések kulcsszavakkal |
| `Skill-ajánló.md` | a skill-/parancsajánló kulcsszavai, szerkeszthető |
| `Kontextus/` | „Rólam”, „A Prompt Buddyról”, `Projektek/` projektkártyák |
| `Módok/` | a módok szerkeszthető jegyzetei |
| `Mentett promptok/` | elmentett promptok |
| `Prompt-napló/` | napi prompt-napló (ha be van kapcsolva) |
| `Heti összefoglaló/` | heti összefoglalók |

## Adatkezelés és költség

- **Mi megy ki a gépről:** a prompt szövege (és a kontextuskártyák, a mód szövege) az Anthropic
  API-ra, ha `api` módban vagy. A Jev bekapcsolásakor a TypeSafe API-ra is. Offline módban semmi.
- **API-kulcsok:** a Windows Hitelesítőadat-kezelőben, soha nem fájlban vagy a vaultban.
- **Helyi adatok** (`%APPDATA%\PromptBuddy\`): `config.json`, a napló (`naplo\`), a költségnapló
  (`usage\`). Ezek nem kerülnek a vaultba, és nem szinkronizálódnak.
- **Költség:** a pontozás és a kérdések olcsó Haiku-hívások; a kék javaslatok és az átírás Sonnet
  5.5. A program a gépelés közbeni újraelemzést ritkítja, és a javaslatok állandó részét
  gyorsítótárazza. A tényleges költség a ⚙ ablak költségnaplójában látszik.

## Tesztek

A tesztek önálló szkriptek, API-hívás nélkül (hamis kliensekkel, ideiglenes mappákban). Egy szkript
futtatása:

```powershell
python tests/test_recommender.py
```

A kimenet végén `MINDEN OK` áll, a kilépési kód 0. Hiba esetén a kód 1, és a hibás ellenőrzések
`[HIBA]` jelöléssel látszanak. Az összes teszt egyszerre (PowerShell):

```powershell
Get-ChildItem tests\test_*.py | ForEach-Object { python $_.FullName; if ($LASTEXITCODE) { "HIBA: $($_.Name)" } }
```

A `tests/compare_*.py` és a `tests/live_*.py` szkriptek **valódi** API-t vagy futó Claude-ablakot
használnak, és pénzbe kerülhetnek. Ezek nem részei az automatikus tesztkészletnek.

## Ismert korlátok

- Csak Windows; csak Python 3.14-en tesztelve.
- A claude.ai böngészős használata kevésbé kipróbált, mint az asztali app és a VS Code.
- A küldés a vágólapon keresztül történik (Ctrl+A, Ctrl+V, Enter). A vágólap szöveges tartalma
  utána visszaáll, egy vágólapon lévő kép viszont nem.
- Ha a `config.json`-ban kézzel érvénytelen értéket adsz meg (például `"fix_level": "x"`), a
  program nem indul el. Ilyenkor javítsd vagy töröld a `config.json` fájlt.
- Hirtelen leálláskor (például áramszünet) a panelben lévő, el nem küldött szöveg elveszhet.
- A skill-ajánló szándékosan óvatos: egyetlen erős szóra (például „táblázat”) még nem ajánl.

## A projekt felépítése

| Fájl | Feladat |
|---|---|
| `app.py` | a felület: panel, szellem-figura, beállítások, tálcaikon, belépési pont |
| `tracker.py`, `winevents.py`, `winutil.py` | a Claude ablakainak és beviteli mezőjének követése (UI Automation) |
| `analyzer.py` | Claude API-hívások: pontozás, kérdések, javaslatok, átírás |
| `jev_client.py` | a TypeSafe Jev pontozó kliense |
| `completer.py` | prediktív szöveg (helyi szókincs + AI) |
| `recommender.py`, `tools_catalog.py`, `tools_default.py` | a skill-/agent-/parancsajánló |
| `modes.py`, `guide.py`, `guidecard.py` | módok és az irányított kártya |
| `vault.py`, `promptlog.py`, `saved.py`, `weekly.py` | vault-jegyzetek |
| `journal.py`, `learner.py`, `history.py`, `relevance.py` | napló, tanulás, mentett promptok |
| `usage.py` | költségnapló |
| `config.py`, `i18n.py`, `lang.py`, `theme.py` | beállítások, feliratok, nyelvfelismerés, témák |
| `tests/` | önálló tesztszkriptek |
| `docs/` | telepítési útmutató (angol és magyar PDF) |
| `research_notes/` | háttérkutatás a predikciós motorhoz (angolul) |

## Licenc

[MIT](LICENSE). A függőségek licence: PySide6 LGPL-3.0, uiautomation Apache-2.0, anthropic és
keyring MIT, psutil BSD-3-Clause.
