"""English starter content for vaults created with the English layout (see vault.Layout).

Written only when the note does not exist yet; afterwards the note belongs to the user.
The Hungarian originals live in vault.py and modes.py.
"""

from __future__ import annotations

ABOUT_ME = """\
---
tags: [prompt-buddy, context]
created: {date}
{felelos}aliases: [About me]
type: background
---
# About me

<!-- Context card: what Prompt Buddy (and Claude) should know about you, so it does not ask again.
Fill in the sections briefly; empty ones are skipped.
Do NOT put secrets, passwords or confidential business data here. -->

## Role and job

## Company, team, who I work for

## Tools and systems I use

## Standing preferences
<!-- e.g. language: English; short answers; bullet points instead of long paragraphs -->

## Frequent kinds of tasks
"""

PROJECT_CARD = """\
---
tags: [prompt-buddy, context]
created: {date}
{felelos}aliases: []
type: background
pb_mode:   # the project's default Prompt Buddy mode, e.g. kodolas, iskola, uzleti, elemzes, dokumentacio, marketing
---
# {name}

<!-- Project card: what Claude already knows in this Claude project (project instructions,
attached files, key decisions). Prompt Buddy does not ask about these and uses them when it
suggests fixes. Keep it short; empty sections are skipped. No secrets or confidential data. -->

## What the project is about

## What Claude already knows in the project (instructions, attached files)

## Usual output (format, language, audience)

## Related note
<!-- e.g. [[Project MOC]] -->
"""

ABOUT_PB = """\
---
tags: [prompt-buddy, context]
created: {date}
{felelos}aliases: []
type: background
---
# About Prompt Buddy

Prompt Buddy is the prompt helper the user is typing in: it sits over Claude's input box, scores
the prompt, asks clarifying questions and suggests fixes. It is not part of the user's task: do not
ask what Prompt Buddy is or what it is for.
"""

BANK = """\
---
tags: [prompt-buddy, question-bank]
created: {date}
{felelos}aliases: [Prompt Buddy question bank]
type: background
---
# Question bank

Every `##` section is one question. Fields: `question`, `when` (when it is worth asking),
`options` (separated by semicolons), `keywords` (offline mode: if none of them is in the prompt, the
information is missing; English and Hungarian keywords both work).
Edit freely; the app re-reads it for every analysis.

## cel
- question: What should the end result be?
- when: the prompt does not say what output you expect
- options: summary; draft; analysis; list of ideas; code
- keywords: create; write; summarize; summarise; analyze; analyse; suggest; explain; generate; translate; készíts; írj; foglald össze; elemezd; javasolj; magyarázd; generálj; fordítsd

## kozonseg
- question: Who is the result for?
- when: the text is for someone else, but it does not say for whom
- options: me; a colleague; management; an external partner
- keywords: for whom; reader; manager; colleague; client; customer; partner; boss; kinek; olvasó; vezető; kolléga; ügyfél; partner; főnök

## formatum
- question: What format do you want?
- when: no format is given (list, table, prose, email)
- options: bullet points; table; prose; email
- keywords: list; table; bullet; email; point; paragraph; format; lista; táblázat; felsorolás; email; pont; bekezdés; formátum

## terjedelem
- question: How long should the answer be?
- when: no length is given
- options: a few sentences; half a page; detailed
- keywords: sentence; page; short; brief; detailed; words; characters; concise; mondat; oldal; rövid; részletes; szó; karakter; tömör

## hatter
- question: What background does Claude need that it cannot know?
- when: the task builds on an internal situation, project or earlier decision that is not described
- options: I'll attach material; I'll describe it briefly; none needed
- keywords: project; background; context; so far; previously; attach; attached; projekt; háttér; kontextus; eddig; korábban; csatol
"""

# mode id -> (title, icon, body); the file name is the title
MODES: dict[str, tuple[str, str, str]] = {
    "kodolas": ("Coding and automation", "💻", """
Programming, scripts, macros (VBA, Python, PowerShell), automation flows (e.g. n8n), debugging.
A good coding prompt gives the runtime, the existing code, the exact error and the acceptance
criteria, so the model does not have to guess.

## What to watch for (questions)
- Language, version, runtime (e.g. Windows, PowerShell 5.1, Python 3.14, Excel VBA, n8n).
- Is there existing code or a file to fit in with? Where does the solution go?
- Input and expected output, ideally with an example.
- For an error: the exact error message and the steps to reproduce it.
- Constraints: no admin rights, allowed libraries, network paths, performance.
- When it is done: acceptance criteria or a test.

## Fix rules
- Instead of "doesn't work": the exact symptom, error message and expected behaviour.
- Name the language, version and environment if missing.
- Ask for a minimal, targeted change that follows the existing style and naming.
- Ask for edge cases to be handled (empty input, wrong format, network error).
- Ask for a test or a check step, and a short explanation of the changes.

## Methods
- Plan first | First describe the plan and the files to change, and only then write code.
- Root cause | Before fixing, reproduce the bug and name its root cause.
- Test | Write a test or a check script that proves the solution works.
- Minimal diff | Change only what is needed, and follow the existing code's style and naming.
- Edge cases | List and handle the edge cases (empty input, wrong format, network error).
- Assumptions | If something is unclear, write down your assumptions before the code.

## Avoid
- A vague request ("fix it", "make it better") without context.
- A code snippet without the environment and the error message.
"""),
    "iskola": ("School and university", "🎓", """
Academic work: essay, assignment, thesis chapter, research summary, exam preparation.
The goal is text usable at university level, backed by sources, with a line of reasoning that is
easy to follow, in a natural, human style, not generic, boilerplate content.
Submitted work falls under the institution's AI-use rules; this mode supports quality and learning,
not hiding authorship.

## What to watch for (questions)
- Subject and level (BSc, MSc, secondary school), the type of task and its length (pages, characters).
- Citation style (APA 7, Harvard), required or recommended reading.
- The grading criteria (rubric), if any.
- What the student already has: own outline, notes, lecture material.
- The specific focus: e.g. for ROI/DCF a theoretical overview, a worked example or a case study.

## Fix rules
- Ask for real, verifiable sources and for uncertain claims to be flagged; no invented sources.
- Ask for the structure of the argument (introduction, literature, method or model, analysis, conclusion).
- Ask for a concrete example or calculation (formulas, assumptions, sensitivity analysis), not just definitions.
- Ask for counterarguments and limitations.
- Natural style: varied sentence length, prose without excessive bullet points, no stock phrases
  ("In conclusion, it can be said", "It is important to note") and no piled-up dashes.
- Build on the user's own notes and voice if given.

## Methods
- Outline first | First make a detailed outline with the sections and main claims, and write the text only after approval.
- Source check | Give a verifiable source for every claim, and flag any figure you are unsure of.
- Rubric | At the end, check the text against the grading criteria and point out the weak spots.
- Learning mode | Explain it step by step, and finish with 3 questions that check understanding.
- Natural style | Write in prose with varied sentence length, without dashes and stock phrases.
- Own voice | Work from the notes and style I gave you, not from generic textbook text.

## Avoid
- Invented or unverifiable sources.
- A generic introduction that would fit any topic.
- Stock phrases, piled-up dashes, every paragraph as a bullet list.
"""),
    "uzleti": ("Business communication", "✉️", """
Email, letter, report, announcement, meeting summary, for colleagues or partners.

## What to watch for (questions)
- Who is the recipient, and what is the relationship (formal or informal, internal or external)?
- What is the goal: to inform, to ask, to request a decision, to coordinate?
- Tone and length.
- Is there a deadline or a concrete request (call to action)?
- Which facts, numbers or attachments should be included?

## Fix rules
- The main point and the request go into the first sentences.
- The request is concrete, with a deadline and an owner.
- State the level of formality and the tone if missing.
- For an email, ask for a subject line.

## Methods
- Point first | Put the main point and the request in the first two sentences.
- Two versions | Give two versions: a more formal one and a more direct one.
- Subject line | Suggest 3 subject lines.
- Tone check | At the end, check that the tone suits the recipient, and mark risky sentences.

## Avoid
- A long, overly polite introduction.
- A vague request without a deadline.
"""),
    "elemzes": ("Analysis and decision support", "📊", """
Data analysis, comparison, preparing a business decision, risk analysis, reports.

## What to watch for (questions)
- What is the decision question, and who decides?
- Which data source, which period, which metrics?
- Which assumptions should it work with?
- Which alternatives should be compared, by which criteria?
- What output is needed: table, executive summary, recommendation?

## Fix rules
- Name the data source, the period and the metrics.
- Ask for assumptions to be stated and uncertainty to be flagged.
- Ask for alternatives and risks, not just one answer.
- Ask for structured output (table, executive summary first).

## Methods
- Executive summary | Start with a 3-5 sentence executive summary and a recommendation.
- Assumptions | List the assumptions in a table, with sources.
- Sensitivity analysis | Show how the result changes when the key assumptions change.
- Decision matrix | Compare the alternatives in a criteria × option matrix, with weights.
- Confidence | For every conclusion, state how certain it is and what could disprove it.

## Avoid
- A conclusion without a data source and period.
- A single "right answer" without alternatives.
"""),
    "dokumentacio": ("Documentation and knowledge base", "🗂️", """
Notes, documentation, guides and decision logs for the Obsidian vault, following the vault's conventions.

## What to watch for (questions)
- Who is it for: my future self, a colleague, a new joiner?
- What kind of note: overview (MOC), guide, concept, background?
- Which project does it belong to, and which notes should it link to?
- A snapshot or a living document?

## Fix rules
- Ask for the vault's conventions to be followed (frontmatter, wikilinks, file names).
- Ask for short, atomic sections and links to related notes.
- For a snapshot, ask for a dated notice.

## Methods
- Vault conventions | Follow the vault's conventions: required frontmatter, file naming, wikilinks.
- Atomic notes | Split it into atomic notes if a concept will be linked from several places.
- Decision log | Record decisions with a date and the reasoning.
- Related | At the end, list the related notes as wikilinks.

## Avoid
- Secrets, passwords or confidential business data in the note.
- Long, unstructured text.
"""),
    "marketing": ("Marketing and creative content", "🎨", """
Social media post, newsletter, website copy, product description, campaign idea.

## What to watch for (questions)
- Who is the target audience (persona), and which of their problems does the content answer?
- Which channel (LinkedIn, newsletter, web), what length?
- What is the brand voice?
- What is the call to action (CTA)?
- How many versions are needed?

## Fix rules
- Name the target audience, the channel and the CTA.
- Ask for several versions in different tones.
- Give the brand voice or a sample text.

## Methods
- Versions | Give 3 versions in different tones (factual, personal, provocative).
- Hook | The first sentence grabs attention with a concrete problem or number.
- Persona | Write it from the audience's point of view: what their problem is, and what they gain.
- A/B | Give 2 headlines or subject lines for an A/B test.

## Avoid
- Generic copy that would fit any product.
- Content without a CTA.
"""),
    "loop": ("Loop engineer", "🔁", """
Writing a loop prompt for a coding agent (e.g. Claude Code): longer, autonomous work that runs in one
session and can also be restarted unchanged and continue (Ralph loop, fresh context), with a /goal
done condition if needed. A good loop prompt is a work plan: how the agent knows where it is, what it
does in the next round, how it knows it is done, what it is allowed to do, and when it stops.

## What to watch for (questions)
- When is it done: a condition the output can prove (e.g. tests green, the app starts)?
- What may it do without asking, and what not (branch, commit, push, install, user data)?
- Where does it keep its state (task list, progress log), and what are the test and run commands?
- When should it stop and ask; is there a round, time or cost budget?

## Checklist
- cel-kesz | Goal and a measurable done condition that the output proves (the /goal checker only sees the conversation).
- feladatlista | Ordered task list with dependencies; marked where work can run in parallel.
- egy-lepes | One task at a time; a clean, working state at the end of every round.
- allapot | State in files (task list + progress log); at start, read the log and the git history and run a basic check.
- ellenorzes | Tests after every step, an end-user check, ideally a separate checker; "done" only with evidence.
- engedelyek | What it may do without asking, and what not.
- megallas | When to stop and ask: UI change, contradiction, N failed attempts, impossible goal.
- keret | Round, time and cost budget; sub-agents only where justified; a commit per step against interruption.
- kontextus | Where the spec, README and CLAUDE.md are; run and test commands.
- tiltasok | Do not rewrite or delete tests; no placeholder implementations; search the code before concluding something is missing.

## Fix rules
- Fill in the missing Checklist items; where the prompt or the CONTEXT does not say, write a
  placeholder (e.g. [test command], [progress log path], [is pushing allowed]); do not invent values.
- The prompt must be repeatable: every round starts from the log, takes the next unfinished item,
  does only that, checks it, commits, and updates the log.
- When rewriting, use these sections: Goal and done condition; Context; Task list; Routine every
  round; Checks; Permissions; Stop points; Budget. If the prompt mentions /goal or can be closed by a
  single provable condition, add a separate block at the end: "/goal done condition:" in a few
  sentences at most, in a form the output can prove.
- The user's facts (paths, commands, names, numbers) stay word for word.
- Do not grant permissions on the user's behalf: the steps allowed without asking are only those the
  task strictly needs (reading, changing the task's files, running tests); push, install, delete,
  the main branch or files outside the task only if the user asked, otherwise as a prohibition or a
  placeholder (e.g. [may it push]).

## Methods
- Progress log | After every step, update [progress log path]: what is done, what comes next, what is stuck.
- Start routine | At the start of every round, read the progress log and the git history, and run a basic check before starting anything new.
- One step | Work on one task at a time; end with a working, committed state.
- Evidence | Mark a task done only when a test or run output proves it.
- Stop | Stop and ask if the user interface would change substantially, if you find a contradiction, or if a step fails three times.
- Budget | Work for at most [budget: rounds or time]; commit every step separately so nothing is lost on interruption.

## Avoid
- An open goal without a done condition ("improve it", "fix it").
- Everything at once ("do the whole thing"); rewriting or deleting the tests.
- Autonomous running without permission and stop rules.
"""),
}
