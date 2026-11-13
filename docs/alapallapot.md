# Alapállapot a refaktor előtt (2026-10-16)

Ez a dokumentum rögzíti, hogyan működött a Prompt Buddy a refaktor (0–8. lépés) előtt. A refaktor
végén ugyanezekkel a mérésekkel és ugyanezzel az ellenőrzőlistával igazoljuk, hogy a felhasználó
által látott működés nem változott.

## Környezet

| | |
|---|---|
| Python | 3.14 (`%LOCALAPPDATA%\Python\pythoncore-3.14-64`) |
| PySide6 | 6.12.0 |
| uiautomation | 2.0.29 |
| anthropic | 1.12.1 |
| keyring | 25.7.0 |
| psutil | 7.2.2 |
| Operációs rendszer | Windows 11 Pro 10.0.26200, rendszergazdai jog nélkül |
| Verziókezelés | MinGit 2.56.0.2 (hordozható, `%LOCALAPPDATA%\Programs\Git`) |

## Automatizált tesztek

| Teszt | Eredmény | Idő |
|---|---|---|
| `tests/test_multilang.py` | 35 OK, 0 hiba | 1 mp |
| `tests/test_jev_client.py` | 27 OK, 0 hiba | 6 mp |
| `tests/test_i18n_target.py` | 35 OK, 0 hiba | 2 mp |
| `tests/compare_jev.py` | nem futott (valódi TypeSafe-kulcs kell) | – |

## Mérések

Indulás a valódi `main()`-nel, ideiglenes beállítás- és naplómappával, 3 futás:

| Futás | `app` import | `main()` → eseményhurok | Összesen | Kilépés a `quit()` után |
|---|---|---|---|---|
| 1 | 585 ms | 705 ms | 1303 ms | 2012 ms |
| 2 | 368 ms | 619 ms | 997 ms | 2022 ms |
| 3 | 410 ms | 170 ms | 601 ms | 2016 ms |

Részidők (külön, csak olvasó mérés, 2026-10-15):

| Lépés | Idő |
|---|---|
| PySide6 import | 178 ms |
| uiautomation import | 83 ms |
| anthropic SDK import (háttérszálon) | 3421 ms |
| saját modulok importja | < 30 ms |
| `journal.read_all` (28 sor, 148 KB) | 4 ms |
| `Learner.refresh` | 6 ms |
| `PhraseModel.build` | 48 ms |
| `PhraseModel.predict` | 0,16 ms / hívás |

## A mérés közben talált hibák

Ezek a refaktor 3. lépésében kerülnek sorra (reprodukálás → gyökérok → javítás):

- **J: indításkori versenyhelyzet.** A 3 futásból 1-ben az anthropic SDK háttérbeli előtöltése
  (`analyzer.warm_up`) `ImportError`-ral elhasalt: körkörös import a pydantic és a PySide6
  import-figyelője (`shibokensupport/feature.py`) között. Feltételezés, még nem igazolt: ilyenkor
  az adott futásban az API-hívások sem működnek.
- **K: lassú kilépés.** Minden futásnál kb. 2,0 mp a kilépés: a `ClaudeTracker.stop()` 2000 ms-os
  `wait()`-je lejár, a szál nem áll le időben.

## Kézi ellenőrzőlista

A refaktor végén mindegyiket a valódi Claude-ablakok fölött kell kipróbálni. Elvárt: ugyanúgy működik, mint most.

**Indítás és leállítás**
- [ ] Az asztali ikonról indul, konzolablak nélkül; a tálcán megjelenik a szellem.
- [ ] Második indítás nem nyit új példányt.
- [ ] Tálca → Kilépés leállítja; a panelben hagyott szöveg „kilépéskor mentve” jelöléssel a naplóba kerül.

**Követés**
- [ ] Claude desktop: a szellem a beviteli doboz jobb oldalán; ablakmozgatáskor és átméretezéskor követi.
- [ ] Claude Code (VS Code): ugyanígy; a mód Kódolásra vált.
- [ ] claude.ai böngészőben: megtalálja a mezőt (élő próba még hátra).
- [ ] Más ablakra váltáskor a szellem és a panel eltűnik, visszaváltáskor visszajön.
- [ ] A 📁 gomb mutatja az aktív Claude-projektet; kattintásra a kártya megnyílik vagy létrejön.

**Panel**
- [ ] Kattintás a szellemre: a panel pontosan a Claude doboza fölé kerül, a tartalommal felfelé nő.
- [ ] Gépelés után kb. 1 mp-cel megjelenik a pontszám (4 szempont + összesen), majd a kérdések sora.
- [ ] Kérdések: lenyitható; egy- és többválasztós; „mindegy”; saját válasz; megválaszolt kérdés újraelemzéskor megmarad.
- [ ] Kék kiemelésű javaslat: Tab = elfogad, Shift+Tab = elvet, Ctrl+Z visszavon; buborék ki/be a ⚙-ban.
- [ ] Prediktív szöveg: halvány folytatás; Tab = egy szó, dupla Tab = az egész, Ctrl+→ = egy szó.
- [ ] Átírás: diff nézet, „Ezt használom” / „Marad az eredeti”; pontszám előtte → utána.
- [ ] Ctrl+Enter: beilleszt és elküld; Esc: csak beilleszt; a vágólap szöveges tartalma visszaáll.
- [ ] Visszajelzés-sor (👍 / 😐 / 👎 / Most nem) az előző elküldött promptra; borostyán pötty a szellemen.
- [ ] Mentés gomb → értesítés; Mentett fül: keresés, kattintás = betöltés, dupla kattintás = beillesztés.
- [ ] Mód- és szintválasztó; a mód felületenként megmarad; a projektkártya `pb_mod:` mezője felülírja.
- [ ] HU / EN / HU+EN nyelvjelző.

**Beállítások (⚙)**
- [ ] Nyelv / Language: azonnal vált (panel, tálcamenü).
- [ ] Mód (API / offline), API-kulcs, pontozás szolgáltatója, TypeSafe-kulcs + „Kapcsolat tesztelése”.
- [ ] Vault-mappa, üvegperem, vault-napló, prediktív szöveg, javaslat-buborék; „Napló mappa megnyitása”.
- [ ] Helyesírási javaslatok: Ki → a már kiemelt helyesírási javaslatok eltűnnek, a következő elemzés csak a többi fajtát hozza (2026-11-12).
- [ ] A kék javaslat buboréka, a kártya lépés-sávja és az egér alatti súgó csak a változást mutatja (pl. „…funkció + [fájl/modul neve]”, „müködik → működik”), nem a teljes cserét (2026-11-12).
- [ ] Bezárás után az app tovább fut.

**Vault és napló**
- [ ] Átíráskor és lezáráskor bejegyzés a `Prompt-napló/ÉÉÉÉ-HH-NN.md`-ben; `#privát` prompt nem kerül bele.
- [ ] Tálca → Heti összefoglaló: elkészül és megnyílik az Obsidianban.
