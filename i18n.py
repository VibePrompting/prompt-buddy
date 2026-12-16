"""Interface language (English / Hungarian): ⚙ Settings → Nyelv / Language.

The primary audience is English-speaking (2026-10-29): English is the default and the
fallback language, Hungarian the second. New language: extend LANGS and add a third column.

Only the interface is translated (buttons, tooltips, status messages, settings, error
messages, the displayed names of modes and levels). Questions, suggestions and the rewrite
still follow the prompt's language (lang.py); vault notes follow the vault's language.

Usage: t("key", name=value). If the English text is missing, the Hungarian one is shown.
"""

from __future__ import annotations

import sys

LANGS = {"en": "English", "hu": "Magyar"}
DEFAULT_LANG = "en"
_lang = DEFAULT_LANG
# the same texts on macOS, in this order
_MAC_TEXT = (("Ctrl+Shift+Space", "⌃⇧Space"), ("Ctrl+Space", "⌃Space"), ("Ctrl+", "⌘"), ("Alt+", "⌥"),
             ("Windows Credential Manager", "macOS Keychain"), ("a Windows hitelesítő-tárába", "a macOS kulcskarikájába"),
             ("a Windows csökkentett", "a macOS csökkentett"), ("If Windows asks", "If macOS asks"))


def set_language(code: str) -> None:
    global _lang
    _lang = code if code in LANGS else DEFAULT_LANG


def current() -> str:
    return _lang


def t(key: str, **kw) -> str:
    pair = _S.get(key)
    if pair is None:
        return key
    text = pair[1] if _lang == "en" and pair[1] else pair[0]
    if sys.platform == "darwin":
        for a, b in _MAC_TEXT:
            text = text.replace(a, b)
    return text.format(**kw) if kw else text


# displayed English name and one-line description of the modes (by mode id);
# the user's own modes created in the vault are shown with the note's name
_MODE_EN = {
    "altalanos": ("General", "Everyday prompts without a special focus."),
    "kodolas": ("Coding & automation",
                "Programming, scripts, macros (VBA, Python, PowerShell), n8n flows, debugging."),
    "iskola": ("School & university",
               "Essays, assignments, thesis chapters, research summaries, exam prep."),
    "uzleti": ("Business communication",
               "Emails, letters, reports, announcements, meeting summaries."),
    "elemzes": ("Analysis & decision support",
                "Data analysis, comparisons, business decisions, risk analysis, reports."),
    "dokumentacio": ("Documentation & knowledge base",
                     "Notes, docs, guides and decision logs for the Obsidian vault."),
    "marketing": ("Marketing & creative content",
                  "Social posts, newsletters, web copy, product descriptions, campaign ideas."),
    "loop": ("Loop engineer",
             "Loop prompts for coding agents: done condition, task list, state, permissions, stops."),
}


# Hungarian names of the built-in modes (shown this way in the Hungarian UI, in an English vault too)
_MODE_HU = {"altalanos": "Általános", "kodolas": "Kódolás és automatizálás",
            "iskola": "Iskola és egyetem", "uzleti": "Üzleti kommunikáció",
            "elemzes": "Elemzés és döntés-előkészítés", "dokumentacio": "Dokumentáció és tudásbázis",
            "marketing": "Marketing és kreatív tartalom", "loop": "Loop engineer"}


def mode_title(mode_id: str, title: str) -> str:
    if _lang == "en" and mode_id in _MODE_EN:
        return _MODE_EN[mode_id][0]
    if _lang == "hu" and mode_id in _MODE_HU:
        return _MODE_HU[mode_id]
    return title


def mode_desc(mode_id: str, desc: str) -> str:
    return _MODE_EN[mode_id][1] if _lang == "en" and mode_id in _MODE_EN else desc


_S: dict[str, tuple[str, str]] = {
    # -- general ----------------------------------------------------------------------
    "hint": ("Ctrl+Enter: küldés  ·  Esc: átadás a {app} mezőjének",
             "Ctrl+Enter: send  ·  Esc: hand over to {app}'s input"),
    "placeholder": ("Írd ide a promptot…   ({hint})", "Type your prompt here…   ({hint})"),
    "on": ("Be", "On"),
    "off": ("Ki", "Off"),
    "lang_hu": ("magyar", "Hungarian"),
    "lang_en": ("angol", "English"),
    "lang_mixed": ("vegyes (magyar és angol)", "mixed (Hungarian and English)"),
    "lang_tip": ("A prompt felismert nyelve: {name}. A kérdések, a javaslatok és az átírás ezen "
                 "a nyelven készülnek.",
                 "Detected prompt language: {name}. Questions, suggestions and the rewrite use "
                 "this language."),
    # -- scoring ----------------------------------------------------------------------
    "dim_cel": ("Cél", "Goal"),
    "dim_kontextus": ("Kontextus", "Context"),
    "dim_szerkezet": ("Szerkezet", "Structure"),
    "dim_konkretsag": ("Konkrétság", "Specificity"),
    "total": ("Összesen", "Total"),
    "scored_by": ("Pontozta: {name}", "Scored by: {name}"),
    "fallback": ("Visszaesés a Haikura: {msg}", "Fell back to Haiku: {msg}"),
    "compare": ("Összevetés: Haiku {h} ({hms} ms) · Jev {j} ({jms} ms)",
                "Comparison: Haiku {h} ({hms} ms) · Jev {j} ({jms} ms)"),
    # -- fix levels and categories -----------------------------------------------------
    "level_0": ("Ki", "Off"),
    "level_1": ("Csiszolás", "Polish"),
    "level_2": ("Pontosítás", "Clarify"),
    "level_3": ("Szerkezet", "Structure"),
    "level_4": ("Átfogó", "Thorough"),
    "level_item": ("Javítás: {name}", "Fixes: {name}"),
    "level_item_off": ("Javítás: ki", "Fixes: off"),
    "level_tip": ("Automatikus javítás erőssége (mint az effort):\n"
                  "Csiszolás: helyesírás, egyértelműség\n"
                  "Pontosítás: + konkrétság, kontextus, formátum\n"
                  "Szerkezet: + tagolás, módszertan\n"
                  "Átfogó: + siker-kritériumok, példák, ellenőrzés\n"
                  "A javasolt rész kéken kiemelve; Tab: elfogad, Shift+Tab: elvet",
                  "Strength of automatic fixes (like effort):\n"
                  "Polish: spelling, clarity\n"
                  "Clarify: + specificity, context, format\n"
                  "Structure: + layout, methods\n"
                  "Thorough: + success criteria, examples, checks\n"
                  "Suggested parts are highlighted in blue; Tab: accept, Shift+Tab: reject"),
    "cat_helyesiras": ("helyesírás", "spelling"),
    "cat_egyertelmuseg": ("egyértelműség", "clarity"),
    "cat_konkretsag": ("konkrétság", "specificity"),
    "cat_kontextus": ("kontextus", "context"),
    "cat_formatum": ("formátum", "format"),
    "cat_szerkezet": ("szerkezet", "structure"),
    "cat_modszertan": ("módszertan", "method"),
    "cat_kriterium": ("siker-kritérium", "success criterion"),
    "cat_pelda": ("példa", "example"),
    "cat_ellenorzes": ("ellenőrzés", "check"),
    # -- suggestion bubble ------------------------------------------------------------
    "accept_tip": ("Elfogadom (Tab)", "Accept (Tab)"),
    "reject_tip": ("Elvetem (Shift+Tab); ebben a promptban nem javasolja újra",
                   "Reject (Shift+Tab); not suggested again for this prompt"),
    "at_end": ("(a végére)", "(at the end)"),
    # -- orb --------------------------------------------------------------------------
    "bubble_suggest": ("Prompt Buddy – javaslatok a következő promptodra. Kattints.",
                       "Prompt Buddy – suggestions for your next prompt. Click."),
    "sugg_hint": ("Tab: elfogad · Alt+1–3: választ", "Tab: accept · Alt+1–3: choose"),
    "notes_n": ("{n} jegyzet", "{n} notes"),
    "s_read_folders": ("Mappák, amelyeket a Prompt Buddy olvashat",
                       "Folders Prompt Buddy may read"),
    "s_vault_finder": ("Jegyzetek keresése", "Finding notes"),
    "finder_local": ("Csak helyi keresés", "Local search only"),
    "finder_ai": ("Helyi keresés + AI, ha bizonytalan", "Local search + AI when unsure"),
    "s_vault_finder_tip": (
        "Csak helyi keresés: a jegyzeteket a gépeden, AI-hívás és költség nélkül választja ki. "
        "Helyi keresés + AI, ha bizonytalan: ha a helyi találat gyenge vagy nem egyértelmű, egy olcsó "
        "modell választ a háttérben, promptonként legfeljebb egyszer (a prompt eleje és legfeljebb 10 "
        "jegyzet címe, mappája és címkéi mennek ki, a jegyzetek szövege nem). Sosem kell rá várnod: "
        "a választása a következő körtől számít.",
        "Local search only: the notes are chosen on your computer, with no AI call and no cost. "
        "Local search + AI when unsure: when the local result is weak or unclear, a cheap model picks "
        "in the background, at most once per prompt (the start of the prompt and the titles, folders "
        "and tags of up to 10 notes are sent, not the notes' text). You never wait for it: its choice "
        "counts from the next round."),
    "s_read_folders_tip": (
        "A kipipált mappák jegyzeteiből a Prompt Buddy rövid kivágatot küld a prompttal (döntések, "
        "feltételezések, nyitott kérdések; legfeljebb kb. 1500 karakter), hogy jobban értse a "
        "célodat. Alapból egy sincs kipipálva; a többi mappához nem nyúl.",
        "From the notes of the ticked folders Prompt Buddy sends a short excerpt with the prompt "
        "(decisions, assumptions, open questions; about 1500 characters at most) to understand your "
        "goal better. None is ticked by default; the other folders are never read."),
    "bubble_pending": ("Prompt Buddy – milyen lett az előző válasz? Kattints.",
                       "Prompt Buddy – how was the last answer? Click."),
    # -- panel -----------------------------------------------------------------------
    "rewrite": ("Átírás", "Rewrite"),
    "rewrite_tip": ("Teljes átírás a válaszaid és a mód alapján, diff nézettel",
                    "Full rewrite based on your answers and the mode, with a diff view"),
    "save": ("Mentés", "Save"),
    "cancel": ("Mégse", "Cancel"),
    "s_cat_general": ("Általános", "General"),
    "s_cat_ghost": ("Szellem", "Ghost"),
    "s_ghost_color": ("Szín", "Colour"),
    "s_ghost_size": ("Méret", "Size"),
    "s_size_s": ("Kicsi", "Small"),
    "s_size_m": ("Közepes", "Medium"),
    "s_size_l": ("Nagy", "Large"),
    "s_ghost_motion": ("Mozgás", "Motion"),
    "s_motion_lively": ("Élénk – sétál és reagál", "Lively – walks and reacts"),
    "s_motion_calm": ("Visszafogott – csak reagál", "Calm – reacts only"),
    "s_motion_off": ("Ki – egy helyben áll", "Off – stays still"),
    "s_ghost_score": ("Score-szín", "Score colour"),
    "s_ghost_score_on": ("Be – piros / zöld", "On – red / green"),
    "s_ghost_score_off": ("Ki – marad a saját színe", "Off – keeps its colour"),
    "s_ghost_score_tip": ("Gyenge promptnál (40 alatt) piros, erősnél (70-től) zöld, közte a saját színe.",
                          "Red for a weak prompt (below 40), green for a strong one (70 and up), "
                          "its own colour in between."),
    "s_ghost_corner": ("Hely", "Position"),
    "s_corner_left": ("A beviteli mező bal felső sarka", "Top left of the input box"),
    "s_corner_right": ("A beviteli mező jobb felső sarka", "Top right of the input box"),
    "s_ghost_preview_tip": ("Előnézet: így fog kinézni és mozogni a választott beállításokkal.",
                            "Preview: how it will look and move with these settings."),
    "s_ghost_try_hop": ("Ugrás", "Hop"),
    "s_ghost_try_flip": ("Szaltó", "Flip"),
    "s_ghost_try_freak": ("Kiakadás", "Freak out"),
    "s_ghost_try_think": ("Gondolkodás", "Think"),
    "s_ghost_try_walk": ("Séta", "Walk"),
    "s_ghost_reduced": ("Ha a Windows csökkentett mozgást kér, a szellem a „Mozgás” beállítástól függetlenül "
                        "egy helyben marad.",
                        "If Windows asks for reduced motion, the ghost stays still whatever “Motion” says."),
    "ghost_color_theme": ("A téma színe", "Follow the theme"),
    "ghost_color_white": ("Fehér", "White"),
    "ghost_color_lavender": ("Levendula", "Lavender"),
    "ghost_color_sky": ("Égkék", "Sky"),
    "ghost_color_rose": ("Rózsa", "Rose"),
    "ghost_color_peach": ("Barack", "Peach"),
    "ghost_color_lemon": ("Citrom", "Lemon"),
    "ghost_color_slate": ("Pala", "Slate"),
    "ghost_color_night": ("Éjszaka", "Night"),
    "s_cat_ai": ("AI szolgáltató", "AI provider"),
    "s_cat_writing": ("Írássegítők", "Writing help"),
    "s_cat_vault": ("Vault és napló", "Vault and log"),
    "s_cat_usage": ("Használat", "Usage"),
    "s_advanced": ("Haladó", "Advanced"),
    "save_tip": ("Mentés a vault {saved} mappájába",
                 "Save to the vault's {saved} folder"),
    "tab_help": ("Segéd", "Assist"),
    "tab_saved": ("Mentett", "Saved"),
    "tab_saved_tip": ("Mentett és korábbi promptok (automatikusan, mentés nélkül is)",
                      "Saved and previous prompts (automatic, no saving needed)"),
    "settings": ("Beállítások", "Settings"),
    "mode_tip": ("Mód: milyen munkához használod most a Prompt Buddyt. Felületenként "
                 "megjegyzi (Claude Code-ban alapból Kódolás).",
                 "Mode: what kind of work you are doing now. Remembered per surface "
                 "(Coding by default in Claude Code)."),
    "use_it": ("Ezt használom", "Use this"),
    "keep_orig": ("Marad az eredeti", "Keep original"),
    "search_ph": ("Keresés a mentett és korábbi promptok közt…", "Search saved and previous prompts…"),
    "not_now": ("Most nem", "Not now"),
    "rate_jo": ("👍 Jó válasz", "👍 Good answer"),
    "rate_kozepes": ("😐 Közepes", "😐 So-so"),
    "rate_ujra": ("👎 Újra kellett kérdeznem", "👎 I had to ask again"),
    "fb_question": ("Milyen lett a {app} válasza erre: „{first}”?",
                    "How was {app}'s answer to: “{first}”?"),
    "fb_thanks": ("Köszönöm, mentve a naplóba.", "Thanks, saved to the log."),
    "saved_hint": ("Kattintás: betöltés a segédbe  ·  Dupla kattintás: beillesztés a {app} mezőjébe",
                   "Click: load into the assistant  ·  Double-click: paste into {app}'s input"),
    "sending": ("Küldés…", "Sending…"),
    "handing": ("Átadás…", "Handing over…"),
    "deliver_failed": ("⚠ {msg} A szöveged megmaradt.", "⚠ {msg} Your text is kept."),
    "analyzing": ("Elemzés…", "Analyzing…"),
    "rewriting": ("Átírás…", "Rewriting…"),
    "covered_gone": ("{n} megválaszolt kérdés eltűnt: már benne van a promptban",
                     "{n} answered question(s) removed: the prompt already covers them"),
    "q_toggle": ("Kérdések ({n}", "Questions ({n}"),
    "q_answered": (", ebből {n} megválaszolva)", ", {n} answered)"),
    "q_filled": ("{n} kitöltve a kontextusból", "{n} filled from context"),
    "q_new": ("{n} új", "{n} new"),
    "fix_error": ("⚠ Javítás: {err}", "⚠ Fixes: {err}"),
    "filled_label": ("Kontextusból kitöltve (kattintással kikapcsolható):",
                     "Filled from context (click to turn off):"),
    "source": ("Forrás: {src}", "Source: {src}"),
    "context": ("kontextus", "context"),
    "why_ask": ("Miért kérdezem: {why}", "Why I ask: {why}"),
    "all": ("Mindegyik", "All"),
    "skip": ("mindegy", "doesn't matter"),
    "skip_tip": ("Ez nem számít ennél a promptnál (a naplóban jelzi, hogy a kérdés felesleges volt)",
                 "Not relevant for this prompt (logged as an unnecessary question)"),
    "own_ph": ("saját válasz…", "your answer…"),
    "own_ph_multi": (" (hozzáadódik a kijelöltekhez)", " (added to the selected ones)"),
    "multi_hint": ("(több is választható)", "(multiple choice)"),
    "proj_open_tip": ("Projektkártya megnyitása az Obsidianban", "Open the project card in Obsidian"),
    "proj_new_tip": ("Ennek a Claude-projektnek még nincs kártyája. Kattints a létrehozásához: "
                     "amit beleírsz, arra a Prompt Buddy nem kérdez rá.",
                     "This Claude project has no card yet. Click to create one: Prompt Buddy "
                     "won't ask about anything you write in it."),
    "mode_by_project": ("Mód a projektkártya alapján: {mode}", "Mode from the project card: {mode}"),
    "mode_by_target": ("Mód a felület alapján ({target}): {mode}",
                       "Mode for this surface ({target}): {mode}"),
    "card_error": ("⚠ A kártya nem hozható létre: {err}", "⚠ Could not create the card: {err}"),
    "score_before_after": ("Pontszám: előtte → utána. ", "Score: before → after. "),
    "score_na": ("Az új pontszám nem számolható. ", "The new score could not be computed. "),
    "diff_note": ("{note}Zöld: új, áthúzott: törölt. Az eredeti nem változik, amíg nem választasz.",
                  "{note}Green: added, struck through: removed. The original stays until you choose."),
    "rewrite_truncated": ("⚠ Az átírás a hosszkorláton megszakadt, a vége hiányozhat.",
                          "⚠ The rewrite hit the length limit; its end may be missing."),
    "improved_in": ("A javított prompt bekerült.", "The improved prompt is in."),
    "nothing_to_save": ("Nincs mit menteni.", "Nothing to save."),
    "save_failed": ("⚠ Mentés sikertelen: {err}", "⚠ Save failed: {err}"),
    "saved_as": ("Mentve: {name}", "Saved: {name}"),
    "folder_unreadable": ("⚠ A mappa nem olvasható: {err}", "⚠ Folder not readable: {err}"),
    "no_match": ("Nincs találat.", "No matches."),
    "no_saved": ("Még nincs korábbi prompt. Amit elküldesz, beillesztesz vagy átíratsz, "
                 "automatikusan ide kerül.",
                 "No previous prompts yet. Everything you send, paste or rewrite appears here "
                 "automatically."),
    "hist_send": ("elküldve", "sent"),
    "hist_paste": ("beillesztve", "pasted"),
    "hist_quit": ("kilépéskor mentve", "saved on quit"),
    "hist_abandon": ("félbehagyva", "abandoned"),
    "hist_rewrite": ("átírás", "rewrite"),
    "saved_hidden": ("{n} további prompt kevésbé vagy nem kapcsolódik ehhez a prompthoz; a "
                     "keresővel mindegyik elérhető.",
                     "{n} more prompts are less or not related to this prompt; search to see all of them."),
    "saved_none_related": ("Egyik korábbi prompt sem kapcsolódik ehhez a prompthoz; a keresővel "
                           "mindegyik elérhető.",
                           "None of the previous prompts relate to this prompt; search to see all of them."),
    "toast_saved": ("Mentve a {saved} mappába:\n{name}", "Saved to the {saved} folder:\n{name}"),
    "open_obsidian": ("Megnyitás az Obsidianban", "Open in Obsidian"),
    # -- guided card ------------------------------------------------------------------
    "g_score": ("Pontszám", "Score"),
    "g_score_empty": ("Még nincs pontszám. Írj legalább pár szót.",
                      "No score yet. Write at least a few words."),
    "g_finish": ("Mondat befejezése", "Finish the sentence"),
    "g_word_note": ("Egy Tab: csak a következő szó", "One Tab: next word only"),
    "g_fix_note": ("{n}/{total}, {category}", "{n}/{total}, {category}"),
    "g_ready": ("Küldésre kész", "Ready to send"),
    "g_send": ("Küldés", "Send"),
    "g_done": ("Kész", "Done"),
    "g_more": ("További műveletek", "More actions"),
    "g_back": ("Vissza a prompthoz", "Back to the prompt"),
    "g_saved": ("Mentett promptok", "Saved prompts"),
    "g_level": ("Javítás szintje", "Fix level"),
    "g_filled": ("Kontextusból kitöltve", "Filled from context"),
    # -- tray -------------------------------------------------------------------------
    "weekly": ("Heti összefoglaló (eddigi hét)", "Weekly summary (this week so far)"),
    "weekly_failed": ("A heti összefoglaló nem készült el: {err}", "The weekly summary failed: {err}"),
    "quit": ("Kilépés", "Quit"),
    # -- settings ---------------------------------------------------------------------
    "settings_title": ("Prompt Buddy – beállítások", "Prompt Buddy – settings"),
    "ui_lang": ("Nyelv / Language", "Nyelv / Language"),
    "ui_lang_tip": ("A felület nyelve. A kérdések, javaslatok és az átírás nyelve a prompt "
                    "nyelvét követi; a vault jegyzetei azon a nyelven maradnak, amelyen a vault készült.",
                    "Interface language. Questions, suggestions and the rewrite follow the "
                    "prompt's language; the vault notes stay in the language the vault was created in."),
    "s_mode": ("Mód", "Mode"),
    "s_mode_api": ("AI (online, a választott szolgáltatóval)", "AI (online, with the chosen provider)"),
    "s_mode_offline": ("Offline (Kérdésbank-kulcsszavak, AI nélkül)", "Offline (question bank keywords, no AI)"),
    "s_llm": ("AI-szolgáltató", "AI provider"),
    "s_llm_anthropic": ("Claude (Anthropic)", "Claude (Anthropic)"),
    "s_llm_openai": ("OpenAI vagy kompatibilis", "OpenAI or compatible"),
    "s_llm_tip": ("Ki végzi a Prompt Buddy AI-munkáját (pontozás, kérdések, javítások, átírás, "
                  "prediktív szöveg). Független attól, hogy Claude vagy ChatGPT fölött dolgozol.",
                  "Who does Prompt Buddy's AI work (scoring, questions, fixes, rewrite, predictive "
                  "text). Independent of whether you work on top of Claude or ChatGPT."),
    "s_key": ("API-kulcs", "API key"),
    "s_key_set": ("(megadva – hagyd üresen, ha nem változtatod)", "(set – leave empty to keep it)"),
    "s_base_url": ("Bázis-URL", "Base URL"),
    "s_base_url_tip": ("Az OpenAI-é: https://api.openai.com/v1. Más OpenAI-kompatibilis végpont is "
                       "megadható (pl. OpenRouter, vagy helyi Ollama: http://localhost:11434/v1; "
                       "helyi végponthoz nem kell kulcs).",
                       "OpenAI's: https://api.openai.com/v1. Any other OpenAI-compatible endpoint "
                       "works too (e.g. OpenRouter, or a local Ollama: http://localhost:11434/v1; "
                       "a local endpoint needs no key)."),
    "s_llm_test": ("Kapcsolat tesztelése", "Test connection"),
    "s_llm_ok": ("Rendben ({model}, {ms} ms)", "OK ({model}, {ms} ms)"),
    "s_llm_needs_key": ("⚠ Ehhez a szolgáltatóhoz add meg az API-kulcsot.",
                        "⚠ Enter the API key for this provider."),
    "s_models": ("Modellek feladatonként", "Models per task"),
    "s_models_tip": ("Választhatsz a listából, vagy beírhatsz más modellnevet (kompatibilis "
                     "végpontnál). A két szolgáltató modelljei külön tárolódnak.",
                     "Pick from the list or type another model name (for a compatible endpoint). "
                     "The two providers' models are kept separately."),
    "s_model_price": ("{inp} / {out} $ millió tokenenként (be / ki)",
                      "${inp} / ${out} per million tokens (in / out)"),
    "s_m_analyze": ("Pontozás, 1. szintű javítás", "Scoring, level-1 fixes"),
    "s_m_questions": ("Tisztázó kérdések", "Clarifying questions"),
    "s_m_rewrite": ("Javítás 2. szinttől, átírás", "Fixes from level 2, rewrite"),
    "s_m_complete": ("Prediktív szöveg", "Predictive text"),
    "s_m_keywords": ("Skill-kulcsszavak", "Skill keywords"),
    "s_m_suggest": ("Következő-prompt javaslatok", "Next-prompt suggestions"),
    "s_provider": ("Pontozás szolgáltatója", "Scoring provider"),
    "s_prov_haiku": ("A fenti pontozó modell (alapértelmezett)", "The scoring model above (default)"),
    "s_prov_jev": ("Jev (TypeSafe), hibánál a pontozó modell", "Jev (TypeSafe), the scoring model on error"),
    "s_prov_cmp": ("Összevetés: a pontozó modell látszik, a Jev csak naplózódik",
                   "Compare: the scoring model is shown, Jev only logged"),
    "s_prov_tip": ("Melyik modell pontozza a promptot. A kérdéseket, javításokat és az átírást "
                   "mindig a fenti modellek írják.",
                   "Which model scores the prompt. Questions, fixes and the rewrite are always "
                   "written by the models above."),
    "s_jev_key": ("TypeSafe (Jev) API-kulcs", "TypeSafe (Jev) API key"),
    "s_jev_ph": ("TypeSafe API-kulcs", "TypeSafe API key"),
    "s_jev_test": ("Kapcsolat tesztelése", "Test connection"),
    "s_testing": ("Teszt…", "Testing…"),
    "s_failed": ("Nem sikerült: {err}", "Failed: {err}"),
    "s_vault": ("Obsidian vault mappa", "Obsidian vault folder"),
    "s_theme": ("Megjelenés", "Appearance"),
    "s_theme_tip": ("A választás azonnal látszik; a Mentés gomb rögzíti.\n"
                    "Tiszta kártya, Hajnali keret, Beszélő szellem: egyszerre egy javaslat.",
                    "You see the choice right away; Save keeps it.\n"
                    "Clean card, Dawn frame, Talking ghost: one suggestion at a time."),
    "s_dark": ("Sötét mód", "Dark mode"),
    "s_dark_tip": ("A világos kinézeteket sötétre váltja, a beállítások ablakával és a menükkel "
                   "együtt. A már eleve sötét kinézetek színei nem változnak.",
                   "Turns the light looks dark, together with this settings window and the menus. "
                   "Looks that are already dark keep their colors."),
    "theme_clean_card": ("Tiszta kártya", "Clean card"),
    "theme_dawn_frame": ("Hajnali keret", "Dawn frame"),
    "theme_talking_ghost": ("Beszélő szellem", "Talking ghost"),
    "theme_dawn_glass": ("Hajnali üveg", "Dawn glass"),
    "theme_butter_paper": ("Vajpapír", "Butter paper"),
    "theme_dawn_accent": ("Sötétkék, hajnali hangsúllyal", "Navy with a dawn accent"),
    "theme_chameleon": ("Kaméleon", "Chameleon"),
    "s_chameleon_note": (
        "A saját szövegmezőnk észrevétlenül az appé fölött van: az Enter küld, a Shift+Enter új sort kezd. Minden "
        "funkció a szellemre kattintva nyílik. Ha az app mezőjében már van szöveg, oda írsz tovább, mint a „Csak a "
        "szellem” nézetben. Minden beírt prompt az AI-szolgáltatódhoz kerül pontozásra.",
        "Our own text box lies unnoticed on the app's: Enter sends, Shift+Enter starts a new line. A click on the "
        "ghost opens every function. If the app's field already has text, you go on typing there, as in Ghost only. "
        "Every prompt you type goes to your AI provider for scoring."),
    "theme_ghost_only": ("Csak a szellem", "Ghost only"),
    "s_ghost_only_note": (
        "Közvetlenül az app saját mezőjébe írsz; minden funkció a szellemre kattintva nyílik. A szövegbe rajzolt "
        "javaslat, a halvány folytatás és a Tab itt nincs. Minden beírt prompt az AI-szolgáltatódhoz kerül pontozásra.",
        "You type into the app's own field; a click on the ghost opens every function. There are no in-text "
        "highlights, predictive text or Tab here. Every prompt you type goes to your AI provider for scoring."),
    "gm_rewrite": ("Átírás", "Rewrite"),
    "gm_fixes": ("Javaslatok", "Suggestions"),
    "gm_questions": ("Kérdések", "Questions"),
    "gm_score": ("Pontszám", "Score"),
    "gm_mode": ("Mód", "Mode"),
    "gm_save": ("Prompt mentése", "Save prompt"),
    "gm_next": ("Következő prompt", "Next prompt"),
    "gm_tool": ("Beszúrás: {label}", "Insert: {label}"),
    "gm_rate": ("Milyen lett a válasz?", "How was the answer?"),
    "gm_no_fixes": ("Nincs javaslat ehhez a prompthoz.", "No suggestions for this prompt."),
    "gm_no_questions": ("Nincs kérdés ehhez a prompthoz.", "No questions for this prompt."),
    "gm_add_answers": ("Válaszok hozzáadása a prompthoz", "Add the answers to the prompt"),
    "gm_saved_hint": ("Kattintásra a mezőbe kerül, a mostani szöveg helyére.",
                      "A click puts it into the field, in place of the current text."),
    "gm_replacing": ("Beírás…", "Inserting…"),
    "theme_classic": ("Eredeti kék", "Original blue"),
    "s_glow": ("Üvegperem a chat-ablak körül", "Glass edge around the chat window"),
    "s_vault_log": ("Prompt-napló a vaultba", "Prompt log to the vault"),
    "s_vault_log_on": ("Be (minden prompt a {log} mappába)", "On (every prompt to the {log} folder)"),
    "s_vault_log_tip": ("A #privát (vagy #private) jelölésű prompt akkor sem kerül a vaultba.",
                        "Prompts tagged #private (or #privát) never go to the vault."),
    "s_complete": ("Prediktív szöveg (Tab)", "Predictive text (Tab)"),
    "s_next_suggest": ("Következő-prompt javaslatok", "Next-prompt suggestions"),
    "s_next_suggest_tip": ("A válasz végén 2–3 javaslat a következő promptodra (szikra a szellem mellett). "
                           "Ehhez a beszélgetés vége (az utolsó válasz és az utolsó üzeneted) is a "
                           "választott szolgáltatóhoz megy; válaszonként egy olcsó hívás.",
                           "After each answer, 2–3 suggestions for your next prompt (a spark beside the ghost). "
                           "The end of the conversation (the last answer and your last message) is sent "
                           "to the chosen provider for this; one cheap call per answer."),
    "s_complete_ai": ("Helyi szókincs + AI-mondatbefejezés", "Local vocabulary + AI sentence completion"),
    "s_complete_local": ("Csak helyi szókiegészítés (ingyenes, offline)", "Local word completion only (free, offline)"),
    "s_bubble": ("Javaslat-buborék", "Suggestion bubble"),
    "s_bubble_on": ("Be (a kiemelés mellett felugró buborék)", "On (pop-up next to the highlight)"),
    "s_bubble_off": ("Ki (csak kiemelés; a javaslat az egér alatt súgóként)",
                     "Off (highlight only; suggestion as a hover tooltip)"),
    "rerun_tip": ("Újraelemzés most: kérdések és javaslatok (F5). Gépelés közben csak érdemi "
                  "változásnál frissülnek magától.",
                  "Re-analyze now: questions and suggestions (F5). While you type they refresh "
                  "on their own only after meaningful changes."),
    "s_spelling": ("Helyesírási javaslatok", "Spelling suggestions"),
    "s_recommend": ("Skill-ajánló", "Skill suggestions"),
    "s_recommend_tip": ("Gépelés közben ajánl egy illő skillt, agentet vagy parancsot a telepítettek "
                        "közül (helyben, API-költség nélkül). Ctrl+Space: beilleszt, Ctrl+Shift+Space: elvet. "
                        "A kulcsszavak a vault {tools} jegyzetében szerkeszthetők.",
                        "While you type, suggests a matching installed skill, agent or command "
                        "(locally, no API cost). Ctrl+Space inserts, Ctrl+Shift+Space dismisses. Keywords are "
                        "editable in the {tools} note in your vault."),
    "s_auto_keywords": ("Automatikus kulcsszavak új skillekhez", "Auto keywords for new skills"),
    "s_auto_keywords_tip": ("Ha új skill jelenik meg, amelyik még nincs a {tools} jegyzetben, "
                            "induláskor egyszer a Claude Haiku 5.5-öt hívja (kb. 0,001 $ elemenként), "
                            "és a kulcsszavakat a jegyzet végére írja. Gépelés közben nem hív API-t.",
                            "When a new skill appears that is not yet in the {tools} note, Prompt Buddy "
                            "calls Claude Haiku 5.5 once at startup (about $0.001 per item) and appends "
                            "its keywords to the note. No API calls while you type."),
    "rec_line": ("💡 {label} – {why}   ·   Ctrl+Space: beilleszt · Ctrl+Shift+Space: elvet",
                 "💡 {label} – {why}   ·   Ctrl+Space: insert · Ctrl+Shift+Space: dismiss"),
    "s_spelling_tip": ("Kikapcsolva csak a többi fajta javaslat jelenik meg (egyértelműség, "
                       "konkrétság, formátum…).",
                       "When off, only the other kinds of suggestions appear (clarity, "
                       "specificity, format…)."),
    "s_key_note": ("A kulcs a Windows hitelesítő-tárába kerül, nem fájlba.",
                   "Keys are stored in the Windows Credential Manager, not in a file."),
    "s_log": ("Napló", "Log"),
    "s_open_log": ("Napló mappa megnyitása", "Open log folder"),
    "s_unreadable": ("nem olvasható: {err}", "not readable: {err}"),
    "s_stats_prompts": ("{n} prompt, ebből {sent} elküldve", "{n} prompts, {sent} sent"),
    "s_stats_rewrites": ("javított prompt: {n}, elfogadva: {acc}", "rewrites: {n}, accepted: {acc}"),
    "s_stats_gain": ("átlagos pontszám-változás: {gain:+}", "average score change: {gain:+}"),
    "s_stats_fb": ("visszajelzés: {items}", "feedback: {items}"),
    "s_stats_skipped": ("leggyakrabban kihagyott kérdés: {items}", "most skipped questions: {items}"),
    "s_usage": ("API-használat (30 nap)", "API usage (30 days)"),
    "s_usage_none": ("Még nincs mért API-hívás.", "No API calls measured yet."),
    "s_usage_line": ("{kind}: {calls} hívás, {tok} token, ~{usd} $",
                     "{kind}: {calls} call(s), {tok} tokens, ~${usd}"),
    "s_usage_total": ("Összesen: {calls} hívás, ~{usd} $ (listaáron becsülve)",
                      "Total: {calls} call(s), ~${usd} (estimated at list price)"),
    "s_usage_unpriced": ("{n} hívás modelljének nincs ára a usage.py-ban; az összegben nincs benne.",
                         "{n} call(s) use a model without a price in usage.py; not in the total."),
    "s_usage_tip": ("Hívástípusonként a tokenek és a becsült költség. Promptszöveget nem tárol. "
                    "Részletek: python usage.py",
                    "Tokens and estimated cost per call type. No prompt text is stored. "
                    "Details: python usage.py"),
    "u_score": ("pontozás", "scoring"),
    "u_questions": ("kérdések", "questions"),
    "u_autofix": ("javítás", "fixes"),
    "u_rewrite": ("átírás", "rewrite"),
    "u_complete": ("prediktív szöveg", "predictive text"),
    "u_answer": ("válasz mondatba", "answer to sentence"),
    "u_other": ("egyéb", "other"),
    "s_key_save_failed":("Kulcs mentése sikertelen: {err}", "Saving the key failed: {err}"),
    "s_jev_needs_key": ("⚠ A Jev használatához add meg a TypeSafe API-kulcsot.",
                        "⚠ Enter the TypeSafe API key to use Jev."),
    "s_vault_missing": ("A mappa nem elérhető: {err}", "Folder not available: {err}"),
    # -- errors (analyzer, jev_client, tracker) ---------------------------------------
    "e_no_key": ("Nincs API-kulcs megadva (⚙ Beállítások).", "No API key set (⚙ Settings)."),
    "e_bad_key": ("Érvénytelen API-kulcs (⚙ Beállítások).", "Invalid API key (⚙ Settings)."),
    "e_rate": ("Túl sok kérés, próbáld újra pár másodperc múlva.",
               "Too many requests, try again in a few seconds."),
    "e_conn": ("Nincs kapcsolat az API-val (hálózat).", "No connection to the API (network)."),
    "e_status": ("API-hiba ({code}): {msg}", "API error ({code}): {msg}"),
    "e_refusal": ("A modell ezt a kérést nem dolgozta fel.", "The model declined this request."),
    "e_parse": ("A modell válasza nem értelmezhető.", "Could not parse the model's answer."),
    "e_empty_prompt": ("Üres prompt.", "Empty prompt."),
    "e_no_score": ("A modell nem adott pontszámot.", "The model returned no score."),
    "e_empty_answer": ("Üres válasz érkezett.", "Empty answer."),
    "j_401": ("Érvénytelen TypeSafe API-kulcs (⚙ Beállítások).", "Invalid TypeSafe API key (⚙ Settings)."),
    "j_422": ("A Jev nem fogadta el a kérést (422).", "Jev rejected the request (422)."),
    "j_429": ("A Jev kérés-korlátja betelt (429).", "Jev rate limit reached (429)."),
    "j_529": ("A Jev túlterhelt (529).", "Jev is overloaded (529)."),
    "j_no_key": ("Nincs TypeSafe API-kulcs megadva (⚙ Beállítások).", "No TypeSafe API key set (⚙ Settings)."),
    "j_paused": ("A Jev átmenetileg szünetel (ismétlődő hibák után), addig a Haiku dolgozik.",
                 "Jev is paused for now (after repeated errors); Haiku scores meanwhile."),
    "j_status": ("Jev API-hiba ({code}).", "Jev API error ({code})."),
    "j_conn": ("Nincs kapcsolat a Jevvel (hálózat vagy időtúllépés).", "No connection to Jev (network or timeout)."),
    "j_parse": ("A Jev válasza nem értelmezhető.", "Could not parse Jev's answer."),
    "j_incomplete": ("A Jev válasza hiányos.", "Jev's answer is incomplete."),
    "j_no_score": ("A Jev nem adott pontszámot.", "Jev returned no score."),
    "j_ok": ("Működik ({ms} ms; teszt-válasz: {p})", "Works ({ms} ms; test answer: {p})"),
    "t_no_input": ("A beviteli mező nem található.", "Input box not found."),
    "t_no_focus": ("Nem sikerült a célablakra fókuszálni.", "Could not focus the target window."),
    "t_sent": ("Elküldve.", "Sent."),
    "t_pasted": ("Beillesztve.", "Pasted."),
    "t_field_changed": ("A szöveg közben megváltozott, ezért nem írtam bele.",
                        "The text has changed since, so nothing was inserted."),
    "mac_perm_title": ("A Prompt Buddy engedélyre vár", "Prompt Buddy needs a permission"),
    "mac_perm_text": (
        "A Claude beviteli mezőjének követéséhez engedélyezd a Prompt Buddyt itt:\nRendszerbeállítások → Adatvédelem és "
        "biztonság → Kisegítő lehetőségek.\n\nUtána a szellem magától megjelenik; ha nem, lépj ki a menüsorban, és "
        "indítsd újra az appot.",
        "To follow Claude's input box, allow Prompt Buddy in:\nSystem Settings → Privacy & Security → "
        "Accessibility.\n\nThe ghost then appears by itself. If it does not, quit from the menu bar and open the app "
        "again."),
    "mac_perm_open": ("Beállítások megnyitása", "Open Settings"),
    "t_field_copied": ("Nem tudtam pontosan a helyére tenni. A vágólapra másoltam: Ctrl+V-vel beillesztheted.",
                       "It could not be placed exactly. It is on the clipboard: paste it with Ctrl+V."),
    "t_error": ("Átadási hiba: {err}", "Hand-over error: {err}"),
    "clipboard_busy": ("A vágólap foglalt.", "The clipboard is busy."),
    # -- startup (console) ------------------------------------------------------------
    "vault_unavailable": ("Figyelem: a vault mappa nem elérhető ({err}). Állítsd át a ⚙ Beállításokban.",
                          "Warning: the vault folder is not available ({err}). Change it in ⚙ Settings."),
    "already_running": ("A Prompt Buddy már fut (tálcaikon: szellem).",
                        "Prompt Buddy is already running (tray icon: ghost)."),
}
