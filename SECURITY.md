# Security policy

## Supported versions

Only the latest release and the `main` branch get security fixes.

## Reporting a vulnerability

Please **do not** open a public issue for a security problem.

Report it privately on GitHub instead: open the repository's **Security** tab and click
**Report a vulnerability**. Describe what you found, how to reproduce it, and what it affects.
You will get an answer as soon as possible; this is a one-person hobby project, so there is no
guaranteed response time.

## What counts

Prompt Buddy runs on your own Windows machine. It reads the input box of the Claude and ChatGPT
apps through UI Automation, stores API keys in the Windows Credential Manager, and sends prompt text
to the AI provider you choose. Examples of what we want to hear about:

- an API key that ends up in a file, a log, the vault or a request where it does not belong;
- prompt text, conversation text or vault notes sent somewhere the settings do not allow
  (for example a vault folder you did not tick, or anything at all in offline mode);
- a prompt tagged `#private` / `#privát` written to the prompt log;
- a way for a web page, a note or a model answer to make Prompt Buddy run code or send text on its own.

Bugs in Claude, ChatGPT or the AI providers' APIs themselves should go to Anthropic or OpenAI.
