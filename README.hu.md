# Prompt Buddy

[English](README.md) · **Magyar**

Személyes prompt-segéd Windowsra. A Claude vagy a ChatGPT beviteli mezője fölé illeszkedik, és
gépelés közben segít jobb promptot írni: pontozza a promptot, tisztázó kérdéseket tesz fel, célzott
javításokat javasol, befejezi a mondatot, és (Claude Code-ban) ajánlja a telepített skilleket,
agenteket és parancsokat. Magyarul és angolul is működik.

A saját AI-munkáját a választott szolgáltató végzi: **Claude (Anthropic)** vagy **OpenAI**, vagy
bármely **OpenAI-kompatibilis** végpont (OpenRouter, helyi Ollama …), feladatonként választható
modellel.

A Prompt Buddy a Claude és a ChatGPT alkalmazásokat **nem módosítja**. Egy saját, átlátszó panelt
tesz az alkalmazás beviteli doboza fölé, és a kész promptot onnan illeszti be.

> **Állapot:** személyes projekt, aktív fejlesztés alatt. Csak Windowson és Python 3.14-en tesztelve.
> Változások verziónként: [CHANGELOG.md](CHANGELOG.md) (angolul). Biztonsági hiba jelzése: [SECURITY.md](SECURITY.md).

> **Független projekt.** A Prompt Buddy nem kapcsolódik az Anthropichoz vagy az OpenAI-hoz, és ők nem
> támogatják vagy szponzorálják. A Claude az Anthropic, a ChatGPT az OpenAI védjegye.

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
| ChatGPT asztali alkalmazás (Windows) | működik |
| chatgpt.com böngészőben | működik, de kevésbé kipróbált |

A beviteli mezőt a Windows UI Automation segítségével követi. Ha az ablak mozog vagy
átméreteződik, a panel vele együtt mozog. A felület és az AI-szolgáltató független egymástól:
írhatsz például ChatGPT-nek úgy, hogy az elemzést a Claude végzi, vagy fordítva.

## Funkciók

### Pontozás
A gépelés rövid szünete után (alapból 1 mp) a prompt pontszámot kap 0–100 között, négy szempont
szerint: cél, kontextus, konkrétság és formátum. A pontozást a szolgáltató pontozó modellje végzi
(alapból Claude Haiku, illetve OpenAI GPT-6 Luna). Választhatóan a TypeSafe **Jev** modell is
pontozhat, vagy a kettő összevethető (lásd [Beállítások](#beállítások)).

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

### Következő-prompt javaslatok
Amikor a Claude vagy a ChatGPT befejezi a válaszát, a Prompt Buddy kiolvassa a beszélgetés végét, és
**1–3 rövid javaslatot készít a következő promptodra**: azt az üzenetet, amit a legvalószínűbben
írnál, a saját szavaiddal. Felhasználja, amit rólad tud: a korábbi promptjaidat, a kontextuskártyáidat és a projektet. A szellem melletti kis **szikra**
jelzi, hogy elkészültek; nyisd meg a panelt, és az üres beviteli mező fölött látod őket. A **Tab** az
elsőt fogadja el, az **Alt+1…3** a választottat. Elfogadás után semmi sem indul magától (prediktív
szöveg, pontozás, kérdések, javítások), amíg magad bele nem írsz. A javaslat sosem írja felül a
vázlatodat, és az irányított témákban nem jelenik meg. Válaszonként egy olcsó hívás (Haiku 5.5 /
GPT-6 Luna); a ⚙ Beállításokban kikapcsolható. `api` módban minden támogatott felületen működik.

### Skill-, agent- és parancsajánló
A Claude-felületeken gépelés közben a mező alatt egy sor ajánl egy illő, **telepített** Claude Code
skillt, agentet vagy parancsot, egymondatos magyarázattal (például ötlet tervezésekor a brainstorming skillt, hibakeresésnél
a debugging skillt).

- **Ctrl+Space** beilleszti. Claude Code-ban `/azonosító` formában a prompt elejére, a claude.ai-on
  és az asztali appban egy kérő mondattal (például „Használd a docx skillt.”).
- **Ctrl+Shift+Space** elveti. Az elvetett elemet ennél a promptnál többet nem ajánlja.
- Helyben fut, **API-költség nélkül**. A kulcsszavak a vaultban, a `Skill-ajánló.md` jegyzetben
  szerkeszthetők.
- Választható: új skillhez a „Skill-kulcsszavak” modell automatikusan kulcsszavakat ír (Claude
  Haiku 5.5-tel kb. 0,001 $ elemenként).
- Ezek az ajánlások Claude-specifikusak, a ChatGPT-n nem jelennek meg.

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
projektedről szólnak. A Claude asztali appban és a claude.ai-on az aktív projektet a program
felismeri, és a hozzá tartozó kártyát használja.

### A saját jegyzeteid mint kontextus
A Prompt Buddy a **saját jegyzeteidet** is elolvashatja, hogy jobban értse, miről szól egy prompt:
a már leírt döntéseidet, feltételezéseidet és nyitott kérdéseidet. A mappákat a ⚙ Beállítások →
*Vault és napló* → *Mappák, amelyeket a Prompt Buddy olvashat* résznél választod ki; **alapból egy
sincs kipipálva**, a többi mappához nem nyúl. Amikor a prompt már kiforrott (kérdések, kék
javaslatok, átírás, következő-prompt javaslatok), egy helyi kereső (AI-hívás és költség nélkül) a
cím, a más nevek, a címkék és a fejezetcímek alapján megtalálja a 2–3 illő jegyzetet (a magyar
ragozást is kezeli, az aktív projekt előnyt kap). A prompttal csak rövid kivágat megy ki: a
döntések / feltételezések / nyitott kérdések fejezetei, legfeljebb kb. 1 500 karakter. A
kiválasztott jegyzetek a prompt szerkesztése közben megmaradnak. A panelen a **📎 N jegyzet**
jelzés mutatja, melyik jegyzeteket használta (a címek a buborékban). A Prompt Buddy saját mappáit
(mentett promptok, napló, heti összefoglaló) és a OneDrive „csak online” fájljait sosem olvassa.

A **Jegyzetek keresése → Helyi keresés + AI, ha bizonytalan** beállítással (alapból: *Csak helyi
keresés*) ha egy prompt helyi találata gyenge vagy nem egyértelmű, a háttérben egy olcsó hívás (a
javaslatok modellje) választ: a prompt elejét és legfeljebb 10 jelölt jegyzet címét, mappáját és
címkéit kapja meg, a szövegüket soha. Sosem kell rá várnod: az aktuális kör a helyi találattal megy
ki, az AI választása a következő körtől számít. Promptonként legfeljebb egy ilyen hívás; a
*Használat* lapon `notes` néven látszik.

### Mentett promptok
A **Mentett** fülön minden korábbi prompt megtalálható. A program relevancia szerint ajánl
közülük (legfeljebb 10-et), hogy egy jól bevált promptot újra tudj használni.

### Napló, visszajelzés és tanulás
- Minden munkamenet egy helyi naplóba kerül (`%APPDATA%\PromptBuddy\naplo\`).
- Küldés után a panel megkérdezi, milyen lett a válasz (jó / közepes / újra kellett kérdeznem).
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

A **Kaméleon** olyan láthatatlan megjelenés, amelyben a szövegbe rajzolt segítség is megmarad: a Prompt Buddy
szövegmezője az app szövegsorán fekszik, és átveszi a színét és a betűjét, így csak a szellem látszik. A funkciók a
szellem menüjéből nyílnak, mint a „Csak a szellem” nézetben. Jó tudni:

- **Az Enter küld, a Shift+Enter új sort kezd** (csak itt). Az **Esc** elküldés nélkül az app mezőjébe teszi a szöveget.
- Magától átveszi a billentyűzetet, amikor az app üres mezője kapná meg. Az első karakterként beírt „/” vagy „@”,
  valamint az olyan gyorsbillentyűk, mint a Ctrl+N, az apphoz kerülnek.
- Ha az app mezőjében már van szöveg (piszkozat, parancs), vagy a színe nem utánozható, a szövegmező félreáll, és a
  mező kiürüléséig minden úgy működik, mint a „Csak a szellem” nézetben.
- Szöveg közben a „@” csak egy karakter: fájl említéséhez kezdd „@”-cal, vagy használd a „Csak a szellem” nézetet.
- Minden beírt prompt az AI-szolgáltatódhoz kerül pontozásra; a prediktív szöveg a saját beállítását követi.

A **Csak a szellem** a másik láthatatlan megjelenés: a beviteli dobozon nincs semmi, közvetlenül az app
saját mezőjébe írsz, és csak a szellem látszik. Rákattintva menü nyílik (Átírás, Javaslatok, Kérdések, Pontszám,
Mód, Mentett promptok, Beállítások …), a kártyái a szellem fölött jelennek meg. Amit elfogadsz, elküldés nélkül
bekerül az app mezőjébe; ha közben tovább írtál, nem ír bele semmit. Jó tudni:

- A szövegbe rajzolt kiemelés, a prediktív szöveg és a **Tab** itt nincs.
- A támogatott appok mezőjébe írt **minden prompt** az AI-szolgáltatódhoz kerül pontozásra, nem csak az, amit a
  megnyitott panelbe írsz. Kérdéseket és javaslatokat csak a menü megnyitásakor kér.
- Az átírás az egész szöveget cseréli, ezért a benne lévő `@fájl` említések sima szöveggé válnak. Egy-egy javaslat
  csak a saját részét módosítja.
- Egy prompt csak akkor kerül elküldöttként a naplóba, ha megjelenik a beszélgetésben; ehhez be kell kapcsolni a
  következő prompt javaslatait.

### A szellem
A kis pixeles szellem a beviteli mező tetején ül (nyitott panelnél a panel tetején), és rá kattintva
nyílik meg a panel. Időnként sétál egyet, ugrik vagy szaltózik, hosszabb tétlenség után elalszik.
Gondolatfelhő jelenik meg a feje fölött, amíg a pontszám készül. Gyenge promptnál (40 alatt) piros
lesz és kiakad, erősnél (70-től) zöld lesz és ugrik, zöld prompt elküldésekor szaltózik. A színét,
méretét, a mozgását, a Score-színt és a kiinduló sarkát a ⚙ Beállítások → *Szellem* lapon választhatod
ki, élő előnézettel. Ha a Windows csökkentett mozgást kér, a szellem egy helyben marad.

### Nyelvek
A felület nyelve angol vagy magyar. A kérdések, a javaslatok és az átírás mindig a **prompt
nyelvét** követik, amelyet a program automatikusan felismer (magyar, angol vagy vegyes).

### Offline mód
API-kulcs nélkül is használható: ilyenkor a kérdések a vault `Kérdésbank.md` jegyzetének
kulcsszavaiból jönnek, a szövegjóslás a helyi szókincsből. Az ajánló is működik offline.

---

## Követelmények

- **Windows 10 vagy 11.** A program a Windows UI Automationt használja.
- **Macen** (macOS 14-től) egy első tesztverzió érhető el: [letöltés és telepítési útmutató](https://github.com/VibePrompting/prompt-buddy/releases/tag/v0.2.0-mac.1). A valódi
  appokban még nem próbáltuk ki. Kisegítő lehetőségek engedély kell hozzá, a Kaméleonhoz Képernyőfelvétel is; a
  **Ctrl** helyett a **⌘** billentyűt használd.
- **Python 3.14.** Ezen tesztelve; régebbi verziókon nincs kipróbálva.
- **API-kulcs az AI-funkciókhoz** (pontozás, kérdések, javaslatok, átírás), ezek egyike:
  - **Anthropic**-kulcs (<https://console.anthropic.com>), vagy
  - **OpenAI**-kulcs (<https://platform.openai.com>), vagy
  - bármely **OpenAI-kompatibilis** végpont (OpenRouter, Groq …); egy helyi végponthoz (például
    Ollama) nem kell kulcs.

  Ezek nélkül csak az offline mód működik. A Prompt Buddy API-használatát a szolgáltató számlázza;
  a ChatGPT Plus előfizetés ezt nem tartalmazza.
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
3. Válaszd ki az **AI-szolgáltatót** (Claude vagy OpenAI / kompatibilis), és add meg az
   **API-kulcsát**. A kulcs a Windows Hitelesítőadat-kezelőjébe kerül, nem fájlba. A **Kapcsolat
   tesztelése** gomb egy apró hívással ellenőrzi. Nézd át vagy módosítsd a **feladatonkénti modelleket**.
4. Add meg az **Obsidian vault mappát**. A program ebben létrehozza a `50 Prompt Buddy` mappát az
   alapjegyzetekkel; meglévő fájlt soha nem ír felül.
5. Válaszd ki a felület nyelvét, a témát és a többi beállítást, majd **Mentés**.

A beállítások a `%APPDATA%\PromptBuddy\config.json` fájlba kerülnek. Minden beállítás és
alapértéke megtalálható a [config.example.json](config.example.json) fájlban. Ezt nem kell
használnod, a program első induláskor magától létrehozza a sajátját.

## Használat

1. Nyisd meg a Claude asztali appot, a Claude Code-ot a VS Code-ban, a claude.ai-t, a ChatGPT
   asztali appot vagy a chatgpt.com-ot.
2. A beviteli mező tetején, a bal felső sarokban megjelenik a Prompt Buddy kis **szellem** figurája.
   Kattints rá: megnyílik a panel, pontosan a beviteli doboz fölött, és a szellem átugrik a tetejére.
3. Írd be a promptot a panelbe. Rövid szünet után megjelenik:
   - a **pontszám** (jobb alul),
   - a **kérdések** (lenyitható sor),
   - a **kék javaslatok** és a **szellemszöveg**,
   - az **ajánló sor** a mező alatt, ha illik egy skill vagy parancs.
4. Fogadd el, amit szeretnél (Tab, Ctrl+Space), válaszolj a kérdésekre, vagy kérj **Átírást**.
5. **Ctrl+Enter** elküldi a promptot. **Esc** csak beilleszti az alkalmazás mezőjébe, elküldés
   nélkül.
6. A válasz után a panel megkérdezi, milyen lett. A visszajelzésből tanul.

A tálcaikon menüje: **Beállítások**, **Heti összefoglaló (eddigi hét)**, **Kilépés**.

## Gyorsbillentyűk

| Billentyű | Mit csinál |
|---|---|
| Ctrl+Enter | a prompt elküldése (Claude vagy ChatGPT) |
| Esc | beillesztés az alkalmazás mezőjébe, küldés nélkül |
| Tab | szellemszöveg: a következő szó; ha nincs szellemszöveg: a kék javaslat elfogadása |
| Tab, Tab (gyorsan) | a teljes szellemszöveg elfogadása |
| Tab (üres beviteli mező) | az első következő-prompt javaslat elfogadása |
| Alt+1…3 (üres beviteli mező) | a választott következő-prompt javaslat elfogadása |
| Ctrl+→ | a szellemszöveg következő szava |
| Shift+Tab | a kék javaslat elvetése |
| Ctrl+Space | a skill-/parancsajánlás beillesztése |
| Ctrl+Shift+Space | a skill-/parancsajánlás elvetése |
| F5 | újraelemzés most (kérdések és javaslatok) |
| Alt+1…9 | irányított témában: válasz a kérdésre |
| Ctrl+Z | bármely elfogadott javaslat visszavonása |

## Beállítások

A ⚙ ablakban (vagy a `config.json` fájlban). Az ablak bal oldalán hat lap van: **Általános**
(nyelv, megjelenés), **Szellem** (szín, méret, mozgás, Score-szín, hely, élő előnézettel), **AI szolgáltató** (mód, szolgáltató, kulcs; a feladatonkénti modellek és a
Jev-pontozás a *Haladó* részben), **Írássegítők** (prediktív szöveg, javaslatok, helyesírás,
ajánlások), **Vault és napló** és **Használat** (statisztika és API-költség). Egy **Mentés** gomb
menti minden lap változását; ha valami hiányzik, a Mentés megnyitja azt a lapot.

| Beállítás | `config.json` kulcs | Alapérték | Leírás |
|---|---|---|---|
| Mód | `mode` | `api` | `api`: AI a választott szolgáltatóval; `offline`: AI nélkül, a Kérdésbankból |
| AI-szolgáltató | `llm_provider` | `anthropic` | `anthropic` (Claude) vagy `openai` (OpenAI vagy kompatibilis) |
| API-kulcs | – | – | szolgáltatónként, a Windows Hitelesítőadat-kezelőben (vagy `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`) |
| Bázis-URL | `openai_base_url` | `https://api.openai.com/v1` | csak OpenAI-nál: más OpenAI-kompatibilis végpont, például `http://localhost:11434/v1` (Ollama, kulcs nélkül) |
| Pontozás szolgáltatója | `score_provider` | `haiku` | `haiku` (a lenti pontozó modell), `jev` (hibánál a pontozó modell) vagy `osszevetes` (a pontozó modell látszik, a Jev csak naplózódik) |
| TypeSafe (Jev) API-kulcs | – | – | a Windows Hitelesítőadat-kezelőben |
| Obsidian vault mappa | `vault_path` | `Dokumentumok\ObsidianVault` | ide kerül a `50 Prompt Buddy` mappa |
| Szerző | `author` | üres | a vault-jegyzetek `felelos:` sora; üresen kimarad (csak a `config.json`-ban) |
| Felület nyelve | `ui_lang` | `en` | `en` vagy `hu` |
| Megjelenés | `panel_theme` | `dawn_glass` | a hét téma egyike vagy `ghost_only` |
| Sötét mód | `dark_mode` | ki | |
| Javítás erőssége | `fix_level` | `2` | `0` ki … `4` átfogó (egész szám 0 és 4 között) |
| Helyesírási javaslatok | `fix_spelling` | be | |
| Javaslat-buborék | `suggest_bubble` | be | ki: csak kiemelés, a javaslat súgóként |
| Szellem színe | `ghost_color` | `theme` | `theme` (a téma színe), `white`, `lavender`, `sky`, `rose`, `peach`, `lemon`, `slate` vagy `night` |
| Szellem mérete | `ghost_size` | `s` | `s` (kicsi), `m` (közepes) vagy `l` (nagy) |
| Szellem mozgása | `ghost_motion` | `lively` | `lively` (sétál és reagál), `calm` (csak reagál) vagy `off` (egy helyben áll) |
| Score-szín | `ghost_score_color` | be | gyenge promptnál piros, erősnél zöld |
| Szellem helye | `ghost_corner` | `left` | `left` vagy `right`: a beviteli mező melyik felső sarkából indul |
| Prediktív szöveg | `complete_mode` | `ai` | `off`, `local` (ingyenes, offline) vagy `ai` (helyi + AI) |
| Következő-prompt javaslatok | `next_suggest` | be | minden válasz után 1–3 rövid javaslat a következő promptodra (`api` mód); a beszélgetés végét is elküldi |
| Jegyzetek keresése | `vault_finder` | `local` | `local`: csak helyi keresés (AI-hívás nélkül); `ai`: helyi keresés + egy olcsó AI-választás, ha a helyi találat bizonytalan |
| Mappák, amelyeket a Prompt Buddy olvashat | `vault_read_folders` | egyik sem | a vault felső szintű mappái, amelyek jegyzetei kontextusként használhatók (`api` mód); 2–3 illő jegyzet rövid kivágata megy a prompttal |
| Skill-ajánló | `recommend_tools` | be | |
| Automatikus kulcsszavak új skillekhez | `recommend_auto_keywords` | ki | Haiku 5.5, kb. 0,001 $ elemenként |
| Prompt-napló a vaultba | `vault_log` | be | |
| Gépelési szünet | `pause_ms` | `1000` | ennyi ms szünet után indul a pontozás |
| Legrövidebb elemzett prompt | `min_chars` | `20` | karakter |
| Modellek feladatonként | `analyze_model`, `questions_model`, `rewrite_model`, `complete_model`, `keywords_model` | lásd lent | listából választható vagy tetszőleges modellnév beírható; a két szolgáltató készlete külön marad (`provider_models`) |

Alapértelmezett modellek feladatonként (USD millió tokenenként, bemenet / kimenet):

| Feladat | Claude | OpenAI |
|---|---|---|
| Pontozás, 1. szintű javítás (`analyze_model`) | Haiku 4.5 (1 / 5) | `gpt-6-luna` (0,10 / 0,50) |
| Tisztázó kérdések (`questions_model`) | Haiku 5.5 (0,10 / 0,50) | `gpt-6-luna` |
| Javítás 2. szinttől, átírás (`rewrite_model`) | Sonnet 5.5 (2 / 10) | `gpt-6.2-sol` (2 / 10) |
| Prediktív szöveg (`complete_model`) | Haiku 4.5 | `gpt-6-luna` |
| Következő-prompt javaslatok (`suggest_model`) | Haiku 5.5 | `gpt-6-luna` |
| Skill-kulcsszavak (`keywords_model`) | Haiku 5.5 | `gpt-6-luna` |

Az árak a szolgáltatók árlistáiról származnak (2026. november); használat előtt ott ellenőrizd őket.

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

- **Mi megy ki a gépről:** `api` módban a prompt szövege (és a kontextuskártyák, a mód szövege) a
  választott szolgáltatóhoz (Anthropic, OpenAI vagy a megadott kompatibilis végpont). A Jev
  bekapcsolásakor a TypeSafe API-ra is. Bekapcsolt **következő-prompt javaslatoknál** (ez az
  alapértelmezés) a beszélgetés vége is: az utolsó válasz és az utolsó üzeneted, legfeljebb kb.
  5 000 karakter, válaszonként egyszer. Ha a **Mappák, amelyeket a Prompt Buddy olvashat** résznél
  kipipálsz mappákat, azokból 2–3 illő jegyzet rövid kivágata (legfeljebb kb. 1 500 karakter) is
  megy a prompttal; a többi mappából semmi. A **Jegyzetek keresése → Helyi keresés + AI, ha
  bizonytalan** beállításnál egy bizonytalan prompt első 600 karaktere és legfeljebb 10 ilyen jegyzet
  címe, mappája és címkéi is kimegy egyszer, a választáshoz. Offline módban semmi.
- **API-kulcsok:** a Windows Hitelesítőadat-kezelőben, soha nem fájlban vagy a vaultban.
- **Helyi adatok** (`%APPDATA%\PromptBuddy\`): `config.json`, a napló (`naplo\`), a költségnapló
  (`usage\`). Ezek nem kerülnek a vaultba, és nem szinkronizálódnak.
- **Költség:** a pontozás és a kérdések olcsó hívások (Haiku / Luna); a kék javaslatok és az
  átírás az erősebb modell (Sonnet 5.5 / GPT-6.2 Sol); a következő-prompt javaslat válaszonként egy
  olcsó hívás (Haiku 5.5 / Luna). A program a gépelés közbeni újraelemzést
  ritkítja, és a javaslatok állandó részét gyorsítótárazza (az OpenAI ezt automatikusan teszi). A tényleges költség a ⚙ ablak költségnaplójában látszik.

## Tesztek

A tesztek önálló szkriptek, API-hívás nélkül (hamis kliensekkel, ideiglenes mappákban). Egy szkript
futtatása:

```powershell
python tests/test_recommender.py
```

A kimenet végén `ALL OK` áll, a kilépési kód 0. Hiba esetén a kód 1, és a hibás ellenőrzések
`[FAIL]` jelöléssel látszanak. Az összes teszt egyszerre (PowerShell):

```powershell
Get-ChildItem tests\test_*.py | ForEach-Object { python $_.FullName; if ($LASTEXITCODE) { "HIBA: $($_.Name)" } }
```

A `tests/compare_*.py` és a `tests/live_*.py` szkriptek **valódi** API-t vagy futó Claude-ablakot
használnak, és pénzbe kerülhetnek. Ezek nem részei az automatikus tesztkészletnek.

## Ismert korlátok

- Csak Windows; csak Python 3.14-en tesztelve.
- A claude.ai és a chatgpt.com böngészős használata kevésbé kipróbált, mint az asztali appok és a
  VS Code.
- A ChatGPT-n nincs skill-ajánló, és az aktív ChatGPT-projektet a program még nem ismeri fel.
- Az OpenAI-szolgáltató helyi álszerverrel van tesztelve; valódi OpenAI API-val még nem futott.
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
| `surfaces.py`, `osutil.py` | a Windows és a macOS közös része: a támogatott appok és a rendszersegédek kiválasztása |
| `mac_tracker.py`, `mac_util.py`, `packaging/mac/` | macOS: a beviteli mező követése, ablakok és billentyűk, az app csomagja |
| `chameleon.py` | „Kaméleon”: a szövegmező az app mezőjén, és a mező színének leolvasása |
| `fieldreader.py`, `fixlist.py` | „Csak a szellem”: az app saját mezőjének olvasása és módosítása; a javaslatok listája |
| `ghost.py`, `ghostpreview.py` | a szellem: rajz, színek, mozdulatok és a beállítások előnézete |
| `tracker.py`, `winevents.py`, `winutil.py` | a Claude és a ChatGPT ablakainak és beviteli mezőjének követése (UI Automation) |
| `analyzer.py` | az AI-munka: pontozás, kérdések, javaslatok, átírás |
| `providers.py` | az AI-szolgáltatók: Anthropic, OpenAI és OpenAI-kompatibilis végpontok |
| `nextprompt.py` | következő-prompt javaslatok: mikor ért véget egy válasz, a javaslathívás |
| `vault_reader.py` | a saját jegyzeteid mint kontextus: az engedélyezett mappák tárgymutatója, helyi keresés, kivágatok |
| `jev_client.py` | a TypeSafe Jev pontozó kliense |
| `completer.py` | prediktív szöveg (helyi szókincs + AI) |
| `recommender.py`, `tools_catalog.py`, `tools_default.py` | a skill-/agent-/parancsajánló |
| `modes.py`, `guide.py`, `guidecard.py` | módok és az irányított kártya |
| `vault.py`, `promptlog.py`, `saved.py`, `weekly.py` | vault-jegyzetek |
| `journal.py`, `learner.py`, `history.py`, `relevance.py` | napló, tanulás, mentett promptok |
| `usage.py` | költségnapló |
| `config.py`, `i18n.py`, `lang.py`, `theme.py` | beállítások, feliratok, nyelvfelismerés, témák |
| `tests/` | önálló tesztszkriptek |
| `docs/` | telepítési útmutató (angol és magyar PDF); a `make_guides.py` a szövegéből újragenerálja mindkettőt |
| `research_notes/` | háttérkutatás a predikciós motorhoz (angolul) |

## Licenc

[MIT](LICENSE). A függőségek licence: PySide6 LGPL-3.0, uiautomation Apache-2.0, anthropic és
keyring MIT, psutil BSD-3-Clause. Az OpenAI-szolgáltató csak a Python standard könyvtárát használja.
