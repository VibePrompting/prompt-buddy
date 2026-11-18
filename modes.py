"""Modes (task-specific use): the mode notes in the vault's modes folder (see vault.Layout).

Every mode is an editable note: description, what to watch for when asking, fix rules,
methods ("Name | sentence to insert"), things to avoid. The analyser, the automatic fixes and
the rewrite all get the selected mode's text. The app re-reads it every time, so modes can be
fine-tuned in Obsidian.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import templates_en
import vault

MODES_DIR = "Módok"
GENERAL = "altalanos"

# Surface profile (by the tracker's Target.name): the surface's default mode, until the
# user picks another there (the choice per surface is kept in the config's `target_modes`
# field; the project card's `pb_mod:` field overrides both).
TARGET_DEFAULT_MODE = {"Claude Code (VS Code)": "kodolas"}

# For the model: what to watch for on the given surface (added after the mode text in the analysis).
# The Claude Code agent reads and writes files and runs commands, so a good prompt differs.
TARGET_NOTES = {
    "Claude Code (VS Code)": (
        "SURFACE: Claude Code (VS Code). The prompt is addressed to a coding AGENT that reads and "
        "writes files and runs commands. Check whether the prompt states: which files or folder "
        "it applies to (scope); what must NOT be changed or run; when it is done (acceptance "
        "criteria, tests); when to stop and ask (stop condition); whether a plan is needed first. "
        "Missing items lower the goal (cel) and specificity (konkretsag) scores; ask about them "
        "and suggest additions for them."),
}
# ChatGPT: the prompt goes to ChatGPT, not to Claude (the system prompts speak of Claude)
_CHATGPT_NOTE = ("SURFACE: ChatGPT. The prompt is addressed to ChatGPT (OpenAI), not to Claude: "
                 "wherever these instructions mention Claude as the receiver, mean ChatGPT, and "
                 "never write \"Claude\" into the user's prompt.")
TARGET_NOTES.update({"ChatGPT desktop": _CHATGPT_NOTE, "chatgpt.com": _CHATGPT_NOTE})


def with_target(mode_text: str, target: str) -> str:
    """The mode text extended with the surface note (if any)."""
    note = TARGET_NOTES.get(target, "")
    if not note:
        return mode_text
    return f"{mode_text}\n\n{note}" if mode_text.strip() else note


@dataclass
class Mode:
    id: str
    title: str
    icon: str
    text: str = ""                     # the note's body (for the analyser)
    methods: list[tuple[str, str]] = field(default_factory=list)   # (name, sentence to insert)


def _front(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    meta = {}
    for ln in text[3:end if end > 0 else 0].splitlines():
        k, sep, v = ln.partition(":")
        if sep:
            meta[k.strip()] = v.strip()
    return meta


def _methods(body: str) -> list[tuple[str, str]]:
    out, inside = [], False
    for ln in body.splitlines():
        if ln.startswith("## "):
            inside = ln[3:].strip().lower().startswith(("módszertan", "method"))
            continue
        if inside and ln.lstrip().startswith("- ") and "|" in ln:
            name, _, sentence = ln.lstrip()[2:].partition("|")
            if name.strip() and sentence.strip():
                out.append((name.strip(), sentence.strip()))
    return out


def ensure(vault_path: str) -> Path:
    base = vault.ensure(vault_path) / vault.layout(vault_path).modes
    base.mkdir(exist_ok=True)
    date = time.strftime("%Y-%m-%d")
    en = vault.layout(vault_path).lang == "en"
    for mid, (title, icon, body) in (templates_en.MODES if en else DEFAULT_MODES).items():
        path = base / f"{title}.md"
        if not path.exists():
            if en:
                head = (f"---\ntags: [prompt-buddy, mode]\ncreated: {date}\n{vault.author_line('en')}"
                        f"aliases: [Mode: {title}]\ntype: background\nmode_id: {mid}\nmode_icon: {icon}\n---\n")
            else:
                head = (f"---\ntags: [prompt-buddy, mod]\ncreated: {date}\n{vault.author_line()}"
                        f"aliases: [Mód: {title}]\ntipus: hatter\nmod_id: {mid}\nmod_ikon: {icon}\n---\n")
            path.write_text(f"{head}# {title}\n\n{body.strip()}\n", encoding="utf-8")
    return base


def load(vault_path: str) -> list[Mode]:
    """All modes, General first. Broken/unreadable files are skipped."""
    general = "General" if vault.layout(vault_path).lang == "en" else "Általános"
    modes = {GENERAL: Mode(GENERAL, general, "✳️")}
    try:
        base = ensure(vault_path)
    except OSError:
        return list(modes.values())
    for path in sorted(base.glob("*.md")):
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            continue
        meta = _front(raw)
        mid = meta.get("mod_id") or meta.get("mode_id") or re.sub(r"\W+", "_", path.stem.lower())
        if mid == GENERAL:
            continue
        body = vault._card_body(raw)
        modes[mid] = Mode(mid, path.stem, meta.get("mod_ikon") or meta.get("mode_icon") or "•", body,
                          _methods(body))
    order = [GENERAL] + [m for m in DEFAULT_MODES if m in modes] + \
            [m for m in modes if m != GENERAL and m not in DEFAULT_MODES]
    return [modes[m] for m in order]


def project_mode(vault_path: str, project: str) -> str:
    """The project card's `pb_mod:` (or `pb_mode:`) field, if any: the project's default mode."""
    if not project:
        return ""
    try:
        path = vault.project_card(vault_path, project)
        if not path.exists():
            return ""
        meta = _front(path.read_text(encoding="utf-8"))
        value = meta.get("pb_mod") or meta.get("pb_mode") or ""
        return value.split("#")[0].strip()      # without the YAML comment
    except OSError:
        return ""


# --------------------------------------------------------------------- default modes
DEFAULT_MODES: dict[str, tuple[str, str, str]] = {
    "kodolas": ("Kódolás és automatizálás", "💻", """
Programozás, szkriptek, makrók (VBA, Python, PowerShell), n8n-folyamatok, hibakeresés.
A jó kódoló prompt a futtatókörnyezetet, a meglévő kódot, a pontos hibát és az elfogadási
feltételt adja meg; a modellnek így nem kell találgatnia.

## Mire figyelj (kérdések)
- Nyelv, verzió, futtatókörnyezet (pl. Windows, PowerShell 5.1, Python 3.14, Excel VBA, n8n).
- Van-e meglévő kód vagy fájl, amihez igazodni kell? Hová illeszkedik a megoldás?
- Bemenet és elvárt kimenet, lehetőleg példával.
- Hiba esetén a pontos hibaüzenet és a reprodukálás lépései.
- Korlátok: nincs rendszergazdai jog, engedélyezett könyvtárak, hálózati útvonalak, teljesítmény.
- Mikor kész: elfogadási feltétel vagy teszt.

## Javítási szabályok
- A „nem működik” helyett pontos tünet, hibaüzenet és elvárt viselkedés.
- Nevezze meg a nyelvet, verziót és környezetet, ha hiányzik.
- Kérjen minimális, célzott változtatást, a meglévő stílus és elnevezések követésével.
- Kérje a határesetek kezelését (üres bemenet, hibás formátum, hálózati hiba).
- Kérjen tesztet vagy ellenőrző lépést, és rövid magyarázatot a változtatásokról.

## Módszertanok
- Terv előbb | Először írd le a megoldás tervét és a módosítandó fájlokat, és csak utána írj kódot.
- Gyökérok | Mielőtt javítasz, reprodukáld a hibát, és nevezd meg a gyökérokát.
- Teszt | Írj tesztet vagy ellenőrző szkriptet, ami igazolja, hogy a megoldás működik.
- Minimális diff | Csak a szükséges részt módosítsd, és kövesd a meglévő kód stílusát és elnevezéseit.
- Határesetek | Sorold fel és kezeld a határeseteket (üres bemenet, hibás formátum, hálózati hiba).
- Feltételezések | Ha valami nem egyértelmű, a kód előtt írd le a feltételezéseidet.

## Kerülendő
- Homályos kérés („javítsd meg”, „csináld meg jobban”) kontextus nélkül.
- Kódrészlet a környezet és a hibaüzenet nélkül.
"""),
    "iskola": ("Iskola és egyetem", "🎓", """
Tanulmányi munka: esszé, beadandó, szakdolgozat-fejezet, kutatási összefoglaló, vizsgafelkészülés.
A cél egyetemi szinten használható, forrásokkal alátámasztott, gondolatmenetében követhető
szöveg, természetes, emberi stílusban, és nem általános, sablonos tartalom.
A beadott munkára az intézmény MI-használati szabályai vonatkoznak; ez a mód a minőséget és a
tanulást segíti, nem a szerzőség elrejtését.

## Mire figyelj (kérdések)
- Tantárgy és szint (BSc, MSc, középiskola), a feladat típusa és terjedelme (oldal, karakter).
- Hivatkozási stílus (APA 7, Harvard), kötelező vagy javasolt irodalom.
- Az értékelési szempontok (rubrika), ha vannak.
- Mit tud már a hallgató: saját vázlat, jegyzet, előadásanyag.
- Konkrét fókusz: pl. ROI/DCF esetén elméleti áttekintés, számpélda vagy esettanulmány.

## Javítási szabályok
- Kérjen ellenőrizhető, valós forrásokat, és a bizonytalan állítások jelölését; kitalált forrás nem lehet.
- Kérje a gondolatmenet felépítését (bevezetés, szakirodalom, módszer vagy modell, elemzés, következtetés).
- Kérjen konkrét példát vagy számítást (képletek, feltételezések, érzékenységvizsgálat), ne csak definíciókat.
- Kérje az ellenérvek és a korlátok bemutatását.
- Természetes stílus: változatos mondathossz, folyó szöveg túlzott felsorolás nélkül, a sablonos
  fordulatok („Összefoglalva elmondható”, „Fontos megjegyezni”) és a halmozott gondolatjelek kerülése.
- A felhasználó saját jegyzeteire és hangjára építsen, ha megadta őket.

## Módszertanok
- Vázlat előbb | Először készíts részletes vázlatot a fejezetekkel és a fő állításokkal, és csak jóváhagyás után írd meg a szöveget.
- Forrásellenőrzés | Minden állításhoz adj meg ellenőrizhető forrást, és jelöld, ha egy adatban nem vagy biztos.
- Rubrika | A végén ellenőrizd a szöveget az értékelési szempontok alapján, és jelezd a gyenge pontokat.
- Tanulási mód | Magyarázd el lépésenként, és a végén tegyél fel 3 ellenőrző kérdést a megértéshez.
- Természetes stílus | Írj folyó szövegben, változatos mondathosszal, gondolatjelek és sablonos fordulatok nélkül.
- Saját hang | Az általam megadott jegyzetekből és stílusból dolgozz, ne általános tankönyvi szövegből.

## Kerülendő
- Kitalált vagy ellenőrizhetetlen forrás.
- Általános, bármely témára ráhúzható bevezetés.
- Sablonos fordulatok, halmozott gondolatjelek, minden bekezdés felsorolásként.
"""),
    "uzleti": ("Üzleti kommunikáció", "✉️", """
E-mail, levél, beszámoló, bejelentés, értekezlet-összefoglaló, kollégáknak vagy partnereknek.

## Mire figyelj (kérdések)
- Ki a címzett, milyen a viszony (tegeződés vagy magázódás, belső vagy külső)?
- Mi a cél: tájékoztatás, kérés, döntés kérése, egyeztetés?
- Hangnem és terjedelem.
- Van-e határidő vagy konkrét kérés (call to action)?
- Milyen tények, számok, mellékletek kerüljenek bele?

## Javítási szabályok
- A lényeg és a kérés az első mondatokba kerüljön.
- A kérés legyen konkrét, határidővel és felelőssel.
- Adja meg a tegezést vagy magázást és a hangnemet, ha hiányzik.
- E-mailnél kérjen tárgysort.

## Módszertanok
- Lényeg elöl | Az első két mondatban legyen benne a lényeg és a kérés.
- Két változat | Adj két változatot: egy formálisabbat és egy közvetlenebbet.
- Tárgysor | Javasolj 3 tárgysort.
- Hangnem-ellenőrzés | A végén ellenőrizd, hogy a hangnem illik-e a címzetthez, és jelöld a kockázatos mondatokat.

## Kerülendő
- Hosszú, udvariaskodó bevezetés.
- Homályos kérés határidő nélkül.
"""),
    "elemzes": ("Elemzés és döntés-előkészítés", "📊", """
Adatelemzés, összehasonlítás, üzleti döntés előkészítése, kockázatelemzés, riport.

## Mire figyelj (kérdések)
- Mi a döntési kérdés, és ki dönt?
- Milyen adatforrás, milyen időszak, milyen mutatók?
- Milyen feltételezésekkel dolgozzon?
- Milyen alternatívákat kell összevetni, milyen szempontok szerint?
- Milyen kimenet kell: táblázat, vezetői összefoglaló, ajánlás?

## Javítási szabályok
- Nevezze meg az adatforrást, az időszakot és a mutatókat.
- Kérje a feltételezések kimondását, és a bizonytalanság jelölését.
- Kérjen alternatívákat és kockázatokat, ne csak egy választ.
- Kérjen strukturált kimenetet (táblázat, vezetői összefoglaló elöl).

## Módszertanok
- Vezetői összefoglaló | Kezdd 3-5 mondatos vezetői összefoglalóval és egy ajánlással.
- Feltételezések | Sorold fel a feltételezéseket táblázatban, forrással.
- Érzékenységvizsgálat | Mutasd meg, hogyan változik az eredmény a legfontosabb feltételezések változásával.
- Döntési mátrix | Vesd össze az alternatívákat szempont × opció mátrixban, súlyozással.
- Bizonyosság | Minden következtetésnél jelöld, mennyire biztos, és mi cáfolhatná.

## Kerülendő
- Következtetés adatforrás és időszak nélkül.
- Egyetlen „helyes válasz” alternatívák nélkül.
"""),
    "dokumentacio": ("Dokumentáció és tudásbázis", "🗂️", """
Jegyzetek, dokumentáció, útmutatók, döntésnaplók az Obsidian vaultba, a vault-konvenciók szerint.

## Mire figyelj (kérdések)
- Kinek szól: a jövőbeli énemnek, kollégának, új belépőnek?
- Milyen jegyzettípus (tipus): MOC, útmutató, fogalom, háttér, makró?
- Melyik projekthez kapcsolódik, mely jegyzetekre hivatkozzon?
- Pillanatkép vagy élő dokumentum?

## Javítási szabályok
- Kérje a vault-konvenciók követését (frontmatter: tags, created, felelos, aliases, tipus; wikilinkek).
- Kérjen rövid, atomi szakaszokat, és a kapcsolódó jegyzetek linkelését.
- Pillanatképnél kérje a dátumozott figyelmeztetést.

## Módszertanok
- Vault-konvenció | Kövesd a vault-konvenciókat: kötelező frontmatter, magyar ékezetes fájlnév, wikilinkek.
- Atomi jegyzetek | Bontsd atomi jegyzetekre, ha egy fogalmat több helyről is hivatkozni fogok.
- Döntésnapló | A döntéseket dátummal és indoklással rögzítsd.
- Kapcsolódó | A végén sorold fel a kapcsolódó jegyzeteket wikilinkként.

## Kerülendő
- Titok, jelszó, kereskedelmi adat a jegyzetben.
- Hosszú, tagolatlan szöveg.
"""),
    "marketing": ("Marketing és kreatív tartalom", "🎨", """
Közösségi média poszt, hírlevél, weboldal-szöveg, termékleírás, kampányötlet.

## Mire figyelj (kérdések)
- Ki a célcsoport (persona), milyen problémájára válaszol a tartalom?
- Melyik csatorna (LinkedIn, hírlevél, web), milyen terjedelem?
- Milyen a márkahang?
- Mi a cselekvésre ösztönzés (CTA)?
- Hány változat kell?

## Javítási szabályok
- Nevezze meg a célcsoportot, a csatornát és a CTA-t.
- Kérjen több változatot eltérő hangnemben.
- Adja meg a márkahangot vagy egy mintaszöveget.

## Módszertanok
- Változatok | Adj 3 változatot eltérő hangnemben (tárgyszerű, személyes, provokatív).
- Hook | Az első mondat ragadja meg a figyelmet egy konkrét problémával vagy számmal.
- Persona | Írd meg a célcsoport szemszögéből: mi a problémája, és mit nyer.
- A/B | Adj 2 címsort vagy tárgysort A/B teszthez.

## Kerülendő
- Általános, bármely termékre ráhúzható szöveg.
- CTA nélküli tartalom.
"""),
    # 2026-10-20: loop prompt = a work plan given to a coding agent (e.g. Claude Code), by which
    # the agent works with little intervention until a provable condition is met.
    # Sources: Anthropic "Effective harnesses for long-running agents", Huntley "Ralph",
    # Osmani "Loop engineering", the Claude Code /goal documentation (see the vault MOC).
    "loop": ("Loop engineer", "🔁", """
Loop prompt írása kódoló agentnek (pl. Claude Code): hosszabb, önálló munka, amely egy munkamenetben
is fut, és változatlanul újraindítva is folytatható (Ralph-ciklus, friss kontextussal), igény
esetén /goal kész-feltétellel. A jó loop prompt munkarend: honnan tudja az agent, hol tart, mit
csinál a következő körben, miből tudja, hogy kész, mit szabad neki, és mikor áll meg.

## Mire figyelj (kérdések)
- Mikor kész: a kimenetből igazolható feltétel (pl. a tesztek zöldek, az app elindul)?
- Mit szabad kérdés nélkül, és mit nem (branch, commit, push, telepítés, felhasználói adatok)?
- Hol vezesse az állapotot (feladatlista, haladásnapló), és mi a teszt- és futtatási parancs?
- Mikor álljon meg és kérdezzen; van-e forduló-, idő- vagy költségkeret?

## Szempontlista
- cel-kesz | Cél és mérhető kész-feltétel, amit a kimenet bizonyít (a /goal ellenőrzője csak a beszélgetést látja).
- feladatlista | Feladatlista sorrendben, függőségekkel; jelölve, mi mehet párhuzamosan.
- egy-lepes | Egyszerre egy feladat; minden kör végén tiszta, működő állapot.
- allapot | Állapot fájlban (feladatlista + haladásnapló); induláskor a napló és a git-előzmény olvasása, alapellenőrzés.
- ellenorzes | Tesztek minden lépés után, végfelhasználói próba, lehetőleg külön ellenőrző; „kész” csak bizonyítékkal.
- engedelyek | Mit szabad kérdés nélkül, és mit nem.
- megallas | Mikor álljon meg és kérdezzen: felületi változás, ellentmondás, N sikertelen próba, lehetetlen cél.
- keret | Forduló-, idő- és költségkeret; agent csak indokolt helyen; lépésenkénti commit a megszakadás ellen.
- kontextus | Hol a specifikáció, README, CLAUDE.md; futtatási és tesztparancs.
- tiltasok | Ne írd át és ne töröld a teszteket; ne helyőrző-implementáció; mielőtt „nincs meg”, keress a kódban.

## Javítási szabályok
- A Szempontlista hiányzó elemeit pótold; ami nem derül ki a promptból vagy a KONTEXTUSBÓL, arra
  helyőrzőt írj (pl. [tesztparancs], [naplófájl útvonala], [tilos-e a push]), ne találj ki értéket.
- A prompt ismételhető legyen: minden kör a naplóból indul, a következő nem kész elemet veszi,
  csak azt csinálja meg, ellenőrzi, commitol, frissíti a naplót.
- Átíráskor ez a tagolás: Cél és kész-feltétel; Kontextus; Feladatlista; Munkarend minden körben;
  Ellenőrzés; Engedélyek; Megállási pontok; Keret. Ha a prompt /goal-t említ vagy egyetlen
  igazolható feltétellel zárható, a végére külön blokk: „/goal kész-feltétel:” legfeljebb pár
  mondatban, a kimenetből igazolható formában.
- A felhasználó tényei (útvonalak, parancsok, nevek, számok) szó szerint maradjanak.
- Engedélyt ne adj a felhasználó helyett: a kérdés nélkül megengedett lépések csak a feladathoz
  feltétlenül szükségesek (olvasás, a feladat fájljainak módosítása, tesztfuttatás); push,
  telepítés, törlés, a fő ág vagy a feladaton kívüli fájl csak akkor, ha a felhasználó kérte,
  különben tiltásként vagy helyőrzőként szerepeljen (pl. [szabad-e pusholni]).

## Módszertanok
- Haladásnapló | Minden lépés után frissítsd a [naplófájl útvonala] fájlt: mi kész, mi következik, mi akadt el.
- Induló rutin | Minden kör elején olvasd el a haladásnaplót és a git-előzményt, és futtass alapellenőrzést, mielőtt újat kezdesz.
- Egy lépés | Egyszerre egy feladaton dolgozz; a végén legyen működő, commitolt állapot.
- Bizonyíték | Csak akkor jelölj késznek egy feladatot, ha a teszt vagy a futtatás kimenete igazolja.
- Megállás | Állj meg és kérdezz, ha a felhasználói felület érdemben változna, ha ellentmondást találsz, vagy ha egy lépés háromszori próbára sem sikerül.
- Keret | Legfeljebb [keret: fordulók vagy idő] ideig dolgozz; minden lépést külön commitolj, hogy megszakadáskor semmi ne vesszen el.

## Kerülendő
- Kész-feltétel nélküli, nyitott cél („fejleszd tovább”, „javítsd meg”).
- Minden egyszerre („csináld meg az egészet”); a tesztek átírása vagy törlése.
- Engedély- és megállási szabály nélküli önálló futás.
"""),
}
