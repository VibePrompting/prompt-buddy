# Prompt Buddy

**English** · [Magyar](README.hu.md)

A personal prompt assistant for Windows. It sits on top of the input box of Claude or ChatGPT and
helps you write better prompts while you type: it scores your prompt, asks clarifying questions,
proposes targeted fixes, completes your sentence, and (in Claude Code) suggests the skills, agents
and commands you have installed. It works in English and Hungarian.

Its own AI work runs on the provider you choose: **Claude (Anthropic)** or **OpenAI**, or any
**OpenAI-compatible** endpoint (OpenRouter, a local Ollama …), with the model you pick per task.

Prompt Buddy does **not** modify the Claude or ChatGPT apps. It places its own transparent panel
over the app's input box and pastes the finished prompt from there.

> **Status:** personal project under active development. Tested on Windows with Python 3.14 only.
> Changes per version: [CHANGELOG.md](CHANGELOG.md). Security issues: [SECURITY.md](SECURITY.md).

> **Independent project.** Prompt Buddy is not affiliated with, endorsed by or sponsored by Anthropic or
> OpenAI. Claude is a trademark of Anthropic; ChatGPT is a trademark of OpenAI.

---

## Contents

- [Where it works](#where-it-works)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [First start and setup](#first-start-and-setup)
- [Usage](#usage)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Settings](#settings)
- [The Obsidian vault folder](#the-obsidian-vault-folder)
- [Data handling and cost](#data-handling-and-cost)
- [Tests](#tests)
- [Known limitations](#known-limitations)
- [Project layout](#project-layout)
- [License](#license)

---

## Where it works

| Surface | Status |
|---|---|
| Claude desktop app (Windows) | works |
| Claude Code in VS Code | works |
| claude.ai in a browser (Chrome, Edge, Firefox…) | works, less tested |
| ChatGPT desktop app (Windows) | works |
| chatgpt.com in a browser | works, less tested |

Prompt Buddy follows the input box through Windows UI Automation. When the window moves or
resizes, the panel moves with it. The surface and the AI provider are independent: you can, for
example, write for ChatGPT with Claude doing the analysis, or the other way round.

## Features

### Scoring
After a short pause in typing (1 second by default), the prompt gets a score from 0 to 100 on four
criteria: goal, context, specificity and format. The scoring model of your provider does it
(Claude Haiku or OpenAI GPT-6 Luna by default). Optionally, the TypeSafe **Jev** model can score
instead, or both can run side by side (see [Settings](#settings)).

### Clarifying questions
Prompt Buddy asks about what is missing from the prompt (for example: who it is for, what format you
want, what the deadline is). Your answers are added to the prompt as sentences. The questions sit
behind a collapsible row, and you can pick more than one answer. A question is skipped if the prompt
or your context cards already answer it.

### Blue suggestions (automatic fixes)
Prompt Buddy proposes targeted fixes: spelling, clarity, specificity, format. Suggested parts are
highlighted in blue, with a bubble that shows only the change. **Tab** accepts, **Shift+Tab**
rejects. There are four strength levels (in ⚙ Settings), and spelling suggestions can be turned off
separately. Instead of inventing facts, it suggests placeholders such as `[language and version]`.

### Predictive text (ghost text)
While you type, a faint grey continuation appears after the cursor. **Tab** accepts the next word,
**Tab twice quickly** accepts the whole suggestion, **Ctrl+→** accepts the next word. It draws on two
sources: your own vocabulary (local, free, works offline) and, optionally, AI sentence completion.

### Next-prompt suggestions
When Claude or ChatGPT finishes an answer, Prompt Buddy reads the end of the conversation and prepares
**1–3 short suggestions for your next prompt**: the message you would most likely type, in your own
words. They use what Prompt Buddy knows about you: your earlier prompts, your context cards and the project. A small **spark beside the ghost** shows
that they are ready; open the panel and they are listed above the empty input box. **Tab** takes the
first one, **Alt+1…3** the one you choose. After you accept one, nothing runs on its own (no
predictive text, scoring, questions or fixes) until you type something yourself. Suggestions never
replace a draft and are not shown in the guided themes. One cheap call per answer (Haiku 5.5 /
GPT-6 Luna); switch it off in ⚙ Settings. Works in `api` mode on every supported surface.

### Skill, agent and command suggestions
On the Claude surfaces, while you type, a line below the input box suggests a matching **installed**
Claude Code skill, agent or command, with a one-line reason (for example the brainstorming skill when you plan an idea, or a
debugging skill when you chase a bug).

- **Ctrl+Space** inserts it. In Claude Code it goes at the start of the prompt as `/id`; in claude.ai
  and the desktop app it is inserted as a request sentence (for example "Use the docx skill.").
- **Ctrl+Shift+Space** dismisses it. A dismissed item is not suggested again for that prompt.
- It runs locally, with **no API cost**. The keywords live in your vault, in the `Skill suggestions.md`
  note, and you can edit them.
- Optional: for a newly installed skill, the "skill keywords" model writes the keywords
  automatically (Claude Haiku 5.5: about $0.001 per item).
- These suggestions are Claude-specific and do not appear on ChatGPT.

### Full rewrite
The **Rewrite** button rewrites the whole prompt based on your answers and the selected mode. The
result is shown as a diff, so you can see what changed. It runs only when you press the button,
never while you type.

### Modes
Modes tailored to the task, each with its own questioning and fixing rules:

| Mode | What it is for |
|---|---|
| 💻 Coding & automation | programming, scripts (default in Claude Code) |
| 🎓 School & university | studying, assignments |
| ✉️ Business communication | emails, messages |
| 📊 Analysis & decision support | comparisons, recommendations, reports |
| 🗂️ Documentation & knowledge base | descriptions, guides |
| 🎨 Marketing & creative content | copywriting, campaigns |
| 🔁 Loop engineer | long, repeating agent tasks |
| General | everything else |

Modes are editable notes in your vault (`Modes/` folder), and Prompt Buddy re-reads them every time
it uses them. It remembers the mode you last used on each surface.

### Context cards
Notes in the vault's `Context/` folder ("About me", "About Prompt Buddy", and one card per
project) are passed to the model, so questions and suggestions fit you and
your project. In the Claude desktop app and on claude.ai Prompt Buddy detects the active project
and uses its card.

### Your own notes as context
Prompt Buddy can also read your **own notes** to understand what a prompt is about: the decisions,
assumptions and open questions you already wrote down. You choose the folders in ⚙ Settings →
*Vault and log* → *Folders Prompt Buddy may read*; **none is ticked by default**, and the other
folders are never read. When a prompt has taken shape (questions, blue suggestions, rewrite,
next-prompt suggestions), a local search with no AI call and no cost finds the 2–3 notes that fit it
by title, aliases, tags and headings (Hungarian word endings are tolerated, the active project
counts). Only a short excerpt goes with the prompt: their decision / assumption / open-question
sections, about 1 500 characters at most. The chosen notes stay while you edit the prompt. A
**📎 N notes** mark in the panel shows which notes were used (titles in its tooltip). Prompt Buddy's
own folders (saved prompts, log, weekly summary) and OneDrive "online-only" files are never read.

With **Finding notes → Local search + AI when unsure** (default: *Local search only*), a prompt
whose local result is weak or unclear gets one cheap background call (the suggestion model): it
receives the start of the prompt and the titles, folders and tags of up to 10 candidate notes, never
their text, and picks the fitting ones. You never wait for it: the current round goes out with the
local result, and the AI's choice counts from the next round. At most one such call per prompt; it
shows as `notes` on the *Usage* page.

### Saved prompts
The **Saved** tab lists all your earlier prompts. Prompt Buddy recommends the most relevant ones
(up to 10), so you can reuse a prompt that worked well.

### Log, feedback and learning
- Every session goes to a local log (`%APPDATA%\PromptBuddy\naplo\`).
- After you send a prompt, the panel asks how the answer was (good / so-so / I had to ask again).
- Prompt Buddy learns from the log: suggestion types you often reject are shown less often.
- Optionally, every prompt is also written to a daily note in your vault (`Prompt log/`). Prompts
  tagged **#private** (or **#privát**) are never written there.
- A weekly summary is written to the vault (`Weekly summary/`); you can also request it from the
  tray menu.

### Cost log
⚙ Settings shows your API usage for the last 30 days by call type: number of calls, tokens and
estimated cost. The cost log never stores prompt text.

### Appearance
Seven panel themes: Dawn glass, Butter paper, Navy with a dawn accent, Original blue, Clean card,
Dawn frame, Talking ghost. There is also a dark mode. The "guided" themes (Clean card, Dawn frame,
Talking ghost) show one step at a time.

**Chameleon** is an invisible appearance that keeps the in-text help: Prompt Buddy's text box lies on the app's
own text line and takes its colour and font, so you only see the ghost. Functions open from the ghost's menu, as
in Ghost only. Good to know:

- **Enter sends, Shift+Enter starts a new line** (only here). **Esc** puts the text into the app's field unsent.
- It takes the keyboard by itself when the app's empty field has it. "/" or "@" as the first character, and
  shortcuts such as Ctrl+N, go to the app.
- If the app's own field has text (a draft, a command), or its colour cannot be matched, the text box steps aside
  and everything works as in Ghost only until the field is empty again.
- In the middle of a text "@" is only a character: for file mentions start with "@", or use Ghost only.
- Every prompt you type goes to your AI provider for scoring; predictive text follows its own setting.

**Ghost only** is the other invisible appearance: nothing lies on the input box, you type straight into
the app's own field, and only the ghost is there. A click on it opens a menu (Rewrite, Suggestions,
Questions, Score, Mode, Saved prompts, Settings …); its cards open above the ghost. What you accept goes
into the app's field, unsent; if you have typed meanwhile, nothing is inserted. Good to know:

- There are no in-text highlights, predictive text or **Tab** here.
- **Every prompt you type** into a supported app's field goes to your AI provider for scoring, not only those
  written in an opened panel. Questions and suggestions are requested only when you open the menu.
- A rewrite replaces the whole text, so `@file` mentions in it become plain text. A single suggestion
  changes only its own part.
- A prompt is logged as sent only if it shows up in the conversation, which needs next-prompt suggestions on.

### The ghost
The small pixel ghost sits on top of the input box (on top of the panel while it is open), and
clicking it opens the panel. Now and then it walks, hops or flips, and after a longer idle time it
falls asleep. A thought cloud shows above its head while the score is being computed. For a weak
prompt (below 40) it turns red and freaks out, for a strong one (70 and up) it turns green and hops,
and sending a green prompt makes it flip. Choose its colour, size, motion, score colour and starting
corner in ⚙ Settings → *Ghost*, with a live preview. If Windows asks for reduced motion, it stays still.

### Languages
The interface is in English or Hungarian. Questions, suggestions and rewrites always follow the
**language of your prompt**, which Prompt Buddy detects automatically (English, Hungarian or mixed).

### Offline mode
Prompt Buddy also works without an API key: questions then come from the keywords in the vault's
`Question bank.md` note, and predictive text uses your local vocabulary. Skill
suggestions work offline too.

---

## macOS (test version)

There is a first test version for macOS 14 or newer: [download and install guide](https://github.com/VibePrompting/prompt-buddy/releases/tag/v0.2.0-mac.1).
It follows the Claude app, claude.ai and chatgpt.com in a browser, and Claude Code in VS Code. It was checked
automatically on a page that imitates claude.ai, not yet in the real apps. The ChatGPT desktop app for Mac is not
supported. With **Ctrl** shortcuts press **⌘** instead.

It needs the **Accessibility** permission (to find the input box and to insert text), and for the Chameleon
appearance **Screen Recording** (to read the input box's colour). To build it yourself on a Mac:
`python -m pip install -r requirements.txt pyinstaller`, then
`python -m PyInstaller --noconfirm packaging/mac/PromptBuddy.spec`.

## Requirements

These are for Windows; the Mac app brings its own Python.

- **Windows 10 or 11.** Prompt Buddy uses Windows UI Automation; for a Mac see above.
- **Python 3.14.** Tested on this version; older versions have not been tried.
- **An API key for the AI features** (scoring, questions, suggestions, rewrite), one of:
  - an **Anthropic** key (<https://console.anthropic.com>), or
  - an **OpenAI** key (<https://platform.openai.com>), or
  - any **OpenAI-compatible** endpoint (OpenRouter, Groq …); a local one such as Ollama needs no key.

  Without any of these only offline mode works. Prompt Buddy's API use is billed by the provider;
  a ChatGPT Plus subscription does not include it.
- **An Obsidian vault folder** (recommended). A plain folder works too; Obsidian itself is optional.
- Optional: a TypeSafe API key for the Jev scorer.

You do **not** need administrator rights.

## Installation

Short guide as a PDF: [docs/Installation-Guide.pdf](docs/Installation-Guide.pdf)
(Hungarian: [docs/Telepitesi-utmutato.pdf](docs/Telepitesi-utmutato.pdf)).

1. **Install Python.** Download Python 3.14 from <https://www.python.org/downloads/>. In the
   installer, tick **"Add python.exe to PATH"**.
2. **Get the code.** Either on the GitHub page: **Code → Download ZIP**, then unzip it; or with git:
   ```powershell
   git clone https://github.com/VibePrompting/prompt-buddy.git
   cd prompt-buddy
   ```
3. **Create a virtual environment (recommended) and install the dependencies:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
   If PowerShell refuses to run `Activate.ps1`, run this once first:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
4. **Start it:**
   ```powershell
   python app.py
   ```
   Without a console window: `pythonw app.py`. For troubleshooting: `python app.py --debug`.

### Desktop shortcut (optional)
Create a shortcut with this target:
```
"<project folder>\.venv\Scripts\pythonw.exe" "<project folder>\app.py"
```
You can use `prompt_buddy.ico` as its icon. Only one instance runs at a time, so a double click does
not start a second copy.

## First start and setup

1. After start, the Prompt Buddy icon appears in the system tray (next to the clock).
2. Right-click it → **Settings**.
3. Choose the **AI provider** (Claude or OpenAI / compatible) and enter its **API key**. It is
   stored in the Windows Credential Manager, never in a file. **Test connection** checks it with one
   tiny call. Check or change the **model per task**.
4. Choose your **Obsidian vault folder**. Prompt Buddy creates a `Prompt Buddy` folder in it with
   the starter notes; it never overwrites an existing file.
5. Pick the interface language, the theme and the other options, then click **Save**.

Settings are saved to `%APPDATA%\PromptBuddy\config.json`. Every setting and its default value is
listed in [config.example.json](config.example.json). You don't need to copy it: Prompt Buddy creates
its own file on first start.

## Usage

1. Open the Claude desktop app, Claude Code in VS Code, claude.ai, the ChatGPT desktop app or
   chatgpt.com.
2. A small **ghost** figure appears on top of the input box, at its top-left corner. Click it to open
   the panel, right over the input box; the ghost hops up onto the panel.
3. Type your prompt in the panel. After a short pause you get:
   - the **score** (bottom right),
   - the **questions** (collapsible row),
   - **blue suggestions** and **ghost text**,
   - the **suggestion line** below the input box, if a skill or command fits.
4. Accept what you like (Tab, Ctrl+Space), answer questions, or ask for a **Rewrite**.
5. **Ctrl+Enter** sends the prompt. **Esc** only pastes it into the app's input box, without
   sending.
6. After the answer, the panel asks how it was. Prompt Buddy learns from this feedback.

Tray icon menu: **Settings**, **Weekly summary (this week so far)**, **Quit**.

## Keyboard shortcuts

| Key | What it does |
|---|---|
| Ctrl+Enter | send the prompt (Claude or ChatGPT) |
| Esc | paste into the app's input box without sending |
| Tab | ghost text: next word; without ghost text: accept the blue suggestion |
| Tab, Tab (quickly) | accept the whole ghost text |
| Tab (empty input box) | accept the first next-prompt suggestion |
| Alt+1…3 (empty input box) | accept the chosen next-prompt suggestion |
| Ctrl+→ | next word of the ghost text |
| Shift+Tab | reject the blue suggestion |
| Ctrl+Space | insert the suggested skill / command |
| Ctrl+Shift+Space | dismiss the skill / command suggestion |
| F5 | re-analyze now (questions and suggestions) |
| Alt+1…9 | in a guided theme: answer the question |
| Ctrl+Z | undo an accepted suggestion |

## Settings

In the ⚙ window (or in `config.json`). The window has six pages in a sidebar: **General**
(language, look), **Ghost** (colour, size, motion, score colour, position, with a live preview), **AI provider** (mode, provider, key; the models per task and the Jev scoring
under *Advanced*), **Writing help** (predictive text, suggestions, spelling, recommendations),
**Vault and log** and **Usage** (statistics and API cost). One **Save** button keeps the changes of
every page; if something is missing, Save opens the page that needs it.

| Setting | `config.json` key | Default | Description |
|---|---|---|---|
| Mode | `mode` | `api` | `api`: AI with the chosen provider; `offline`: no AI, uses the question bank |
| AI provider | `llm_provider` | `anthropic` | `anthropic` (Claude) or `openai` (OpenAI or compatible) |
| API key | – | – | per provider, stored in Windows Credential Manager (or `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`) |
| Base URL | `openai_base_url` | `https://api.openai.com/v1` | OpenAI only: another OpenAI-compatible endpoint, e.g. `http://localhost:11434/v1` (Ollama, no key needed) |
| Scoring provider | `score_provider` | `haiku` | `haiku` (the scoring model below), `jev` (falls back to the scoring model on error) or `osszevetes` (comparison: the scoring model is shown, Jev is only logged) |
| TypeSafe (Jev) API key | – | – | stored in Windows Credential Manager |
| Obsidian vault folder | `vault_path` | `Documents\ObsidianVault` | the `Prompt Buddy` folder is created here |
| Author | `author` | empty | the `felelos:` (author) line in vault notes; omitted when empty (only in `config.json`) |
| Interface language | `ui_lang` | `en` | `en` or `hu` |
| Appearance | `panel_theme` | `dawn_glass` | one of the seven themes, or `ghost_only` |
| Dark mode | `dark_mode` | off | |
| Fix strength | `fix_level` | `2` | `0` off … `4` comprehensive (integer 0–4) |
| Spelling suggestions | `fix_spelling` | on | |
| Suggestion bubble | `suggest_bubble` | on | off: highlight only, the suggestion appears as a tooltip |
| Ghost colour | `ghost_color` | `theme` | `theme` (the theme's colour), `white`, `lavender`, `sky`, `rose`, `peach`, `lemon`, `slate` or `night` |
| Ghost size | `ghost_size` | `s` | `s` (small), `m` (medium) or `l` (large) |
| Ghost motion | `ghost_motion` | `lively` | `lively` (walks and reacts), `calm` (reacts only) or `off` (stays still) |
| Score colour | `ghost_score_color` | on | red for a weak prompt, green for a strong one |
| Ghost position | `ghost_corner` | `left` | `left` or `right`: the input box's top corner it starts from |
| Predictive text | `complete_mode` | `ai` | `off`, `local` (free, offline) or `ai` (local + AI) |
| Next-prompt suggestions | `next_suggest` | on | after each answer, 1–3 short suggestions for your next prompt (`api` mode); sends the end of the conversation |
| Finding notes | `vault_finder` | `local` | `local`: local search only (no AI call); `ai`: local search + one cheap AI pick when the local result is unsure |
| Folders Prompt Buddy may read | `vault_read_folders` | none | top-level vault folders whose notes may be used as context (`api` mode); a short excerpt of 2–3 fitting notes goes with the prompt |
| Skill suggestions | `recommend_tools` | on | |
| Auto keywords for new skills | `recommend_auto_keywords` | off | Haiku 5.5, about $0.001 per item |
| Prompt log to the vault | `vault_log` | on | |
| Typing pause | `pause_ms` | `1000` | scoring starts after this many ms of pause |
| Shortest analyzed prompt | `min_chars` | `20` | characters |
| Models per task | `analyze_model`, `questions_model`, `rewrite_model`, `complete_model`, `keywords_model` | see below | pick from the list or type any model name; each provider's set is kept in `provider_models` |

Default models per task (USD per million tokens, input / output):

| Task | Claude | OpenAI |
|---|---|---|
| Scoring, level-1 fixes (`analyze_model`) | Haiku 4.5 (1 / 5) | `gpt-6-luna` (0.10 / 0.50) |
| Clarifying questions (`questions_model`) | Haiku 5.5 (0.10 / 0.50) | `gpt-6-luna` |
| Fixes from level 2, rewrite (`rewrite_model`) | Sonnet 5.5 (2 / 10) | `gpt-6.2-sol` (2 / 10) |
| Predictive text (`complete_model`) | Haiku 4.5 | `gpt-6-luna` |
| Next-prompt suggestions (`suggest_model`) | Haiku 5.5 | `gpt-6-luna` |
| Skill keywords (`keywords_model`) | Haiku 5.5 | `gpt-6-luna` |

Prices from the providers' pricing pages (November 2026); check them there before relying on them.

## The Obsidian vault folder

Prompt Buddy reads and writes **only** its own folder in the vault. A new vault gets it in the
interface language: `Prompt Buddy/` with English names and English starter notes, or
`50 Prompt Buddy/` with Hungarian names if the interface is Hungarian. An existing folder is always
kept as it is (if both exist, the Hungarian one is used); nothing is renamed or overwritten. Notes
may use English or Hungarian field names; both are understood.

| English vault | Hungarian vault | Contents |
|---|---|---|
| `Question bank.md` | `Kérdésbank.md` | question bank for offline mode, with keywords |
| `Skill suggestions.md` | `Skill-ajánló.md` | keywords for the skill / command suggestions, editable |
| `Context/` | `Kontextus/` | context cards ("About me", "About Prompt Buddy") and `Projects/` |
| `Modes/` | `Módok/` | editable notes for the modes |
| `Saved prompts/` | `Mentett promptok/` | saved prompts |
| `Prompt log/` | `Prompt-napló/` | daily prompt log (if enabled) |
| `Weekly summary/` | `Heti összefoglaló/` | weekly summaries |

## Data handling and cost

- **What leaves your machine:** in `api` mode, the prompt text (plus your context cards and the mode
  text) is sent to the chosen provider (Anthropic, OpenAI or the compatible endpoint you set); with
  Jev enabled, also to the TypeSafe API. With **next-prompt suggestions** on (the default), the end
  of the conversation is sent too: the last answer and your last message, at most about 5 000
  characters, once per answer. If you tick folders under **Folders Prompt Buddy may read**, a short
  excerpt (about 1 500 characters at most) of 2–3 fitting notes from those folders goes with the
  prompt; nothing from the other folders. With **Finding notes → Local search + AI when unsure**,
  an unsure prompt also sends its first 600 characters and the titles, folders and tags of up to 10
  of those notes once, for the pick. In offline mode, nothing.
- **API keys:** stored in Windows Credential Manager, never in a file or in the vault.
- **Local data** (`%APPDATA%\PromptBuddy\`): `config.json`, the log (`naplo\`) and the cost log
  (`usage\`). These do not go to the vault and are not synced.
- **Cost:** scoring and questions are cheap calls (Haiku / Luna); blue suggestions and rewrites use
  the stronger model (Sonnet 5.5 / GPT-6.2 Sol); next-prompt suggestions are one cheap call per
  answer (Haiku 5.5 / Luna). Prompt Buddy limits re-analysis while you type and
  caches the fixed part of the suggestion request (OpenAI caches it automatically). The actual cost is shown in the cost log in ⚙ Settings.

## Tests

The tests are standalone scripts with no API calls (fake clients, temporary folders). Run one:

```powershell
python tests/test_recommender.py
```

The output ends with `ALL OK` and exit code 0. On failure the exit code is 1 and the
failed checks are marked `[FAIL]`. Run all of them (PowerShell):

```powershell
Get-ChildItem tests\test_*.py | ForEach-Object { python $_.FullName; if ($LASTEXITCODE) { "FAILED: $($_.Name)" } }
```

The `tests/compare_*.py` and `tests/live_*.py` scripts use the **real** API or a running Claude
window and can cost money. They are not part of the automatic test suite.
`python tests/live_tracker_find.py` compares the input search's speed with the old method on
every open AI window and only reads the screen (no cost). Started with `--debug`, Prompt Buddy
prints the time of every input search as a `[find]` line.

## Known limitations

- Windows only; tested on Python 3.14 only.
- Using it with claude.ai or chatgpt.com in a browser is less tested than the desktop apps and VS Code.
- On ChatGPT there are no skill suggestions, and the active ChatGPT project is not detected yet.
- The OpenAI provider is tested against a local fake server; a run against the real OpenAI API has
  not been done yet.
- The Hungarian interface texts, the Hungarian vault templates and the Hungarian test data stay
  Hungarian on purpose; code comments and test output are in English.
- Sending goes through the clipboard (Ctrl+A, Ctrl+V, Enter). Text on the clipboard is restored
  afterwards; an image on the clipboard is not.
- If you put an invalid value into `config.json` by hand (for example `"fix_level": "x"`), Prompt
  Buddy will not start. Fix or delete `config.json` in that case.
- After a sudden shutdown (for example a power cut) unsent text in the panel can be lost.
- Skill suggestions are deliberately cautious: a single strong word (for example "spreadsheet") is
  not enough on its own.

## Project layout

| File | Responsibility |
|---|---|
| `app.py` | the interface: panel, ghost figure, settings, tray icon, entry point |
| `surfaces.py`, `osutil.py` | what Windows and macOS share: the supported apps, and the choice of system helpers |
| `mac_tracker.py`, `mac_util.py`, `packaging/mac/` | macOS: following the input box, windows and keys, the app bundle |
| `chameleon.py` | "Chameleon": the text box on the app's field, and reading the field's colour |
| `fieldreader.py`, `fixlist.py` | "Ghost only": reading and changing the app's own field; the suggestions as a list |
| `ghost.py`, `ghostpreview.py` | the ghost: pixel art, colours, moves and the Settings preview |
| `tracker.py`, `winevents.py`, `winutil.py` | following the Claude and ChatGPT windows and input box (UI Automation) |
| `analyzer.py` | the AI work: scoring, questions, suggestions, rewrite |
| `providers.py` | the AI providers: Anthropic, OpenAI and OpenAI-compatible endpoints |
| `nextprompt.py` | next-prompt suggestions: when an answer is finished, the suggestion call |
| `vault_reader.py` | your own notes as context: index of the allowed folders, local search, excerpts |
| `jev_client.py` | client for the TypeSafe Jev scorer |
| `completer.py` | predictive text (local vocabulary + AI) |
| `recommender.py`, `tools_catalog.py`, `tools_default.py` | skill / agent / command suggestions |
| `modes.py`, `guide.py`, `guidecard.py` | modes and the guided card |
| `vault.py`, `promptlog.py`, `saved.py`, `weekly.py` | vault notes |
| `journal.py`, `learner.py`, `history.py`, `relevance.py` | log, learning, saved prompts |
| `usage.py` | cost log |
| `config.py`, `i18n.py`, `lang.py`, `theme.py` | settings, UI strings, language detection, themes |
| `tests/` | standalone test scripts |
| `docs/` | installation guide (English and Hungarian PDF); `make_guides.py` rebuilds both from its text |
| `research_notes/` | background research for the prediction engine |

## License

[MIT](LICENSE). Dependency licenses: PySide6 LGPL-3.0, uiautomation Apache-2.0, anthropic and
keyring MIT, psutil BSD-3-Clause. The OpenAI provider uses only the Python standard library.
