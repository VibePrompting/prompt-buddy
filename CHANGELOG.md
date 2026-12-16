# Changelog

All notable changes to Prompt Buddy are listed here. Versions follow
[Semantic Versioning](https://semver.org/); before 1.0 any release can change settings or behaviour.

## [Unreleased]

### Added
- **Ghost only** appearance (⚙ Settings → General → Appearance): no panel on the input box. You type into the
  app's own field, and the ghost's menu and small cards give every function.
- **Chameleon** appearance: an unnoticed text box in the app's own colour and font lies on the app's, so
  in-text suggestions, predictive text and **Tab** work without a visible panel. Enter sends, Shift+Enter starts
  a new line.

- **macOS test version** (macOS 14 or newer): follows the Claude app, claude.ai and chatgpt.com in a browser, and
  Claude Code in VS Code. Not yet tried in the real apps.

### Changed
- The ghost's blue and yellow dots are now a small twinkling spark (suggestions for the next prompt are ready)
  and a small speech bubble (you can rate the last answer), in the ghost's own colour.

## [0.1.0] – 2026-12-01

First public release.

### Where it works
- Claude desktop app, Claude Code in VS Code and claude.ai in a browser.
- ChatGPT desktop app and chatgpt.com in a browser.
- Prompt Buddy places its own panel over the app's input box; it does not modify the apps.

### AI providers
- Claude (Anthropic), OpenAI, or any OpenAI-compatible endpoint (OpenRouter, a local Ollama …),
  with a model chosen per task.
- Offline mode without an API key (question bank keywords and local predictive text).
- API keys are kept in the Windows Credential Manager.

### Features
- Prompt score, clarifying questions, and targeted fixes at four levels shown as blue suggestions.
- Predictive ghost text (local vocabulary, optionally AI).
- Next-prompt suggestions after each answer.
- Skill, agent and command suggestions for Claude Code.
- Full rewrite, modes, context cards, and your own Obsidian notes as context (only the folders you allow).
- Saved prompts, a daily prompt log (`#private` prompts are left out), feedback and learning,
  a weekly summary and a cost log.
- A small pixel ghost on the input box opens the panel. It walks, hops and sleeps, and turns red
  or green by score. A Ghost settings page sets its colour, size, motion and starting corner,
  with a live preview.
- Seven themes, light and dark; English and Hungarian interface.
- Short installation guides in English and Hungarian (`docs/`).

[0.1.0]: https://github.com/VibePrompting/prompt-buddy/releases/tag/v0.1.0
