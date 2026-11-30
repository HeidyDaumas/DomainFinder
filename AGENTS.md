# AGENTS.md: instructions for AI agents working in this repository

## If you were asked to install wordmark-domains

Installing is only half the job. Right after the install, in the same
session, walk the user through the setup. Do not report "done" before the
setup is finished or the user has explicitly chosen to skip it.

Every decision below is an **interactive question**, written ready to use
(header, question, options, default marked "(Recommended)"). Use your
multiple-choice question tool: AskUserQuestion in Claude Code, or your
platform's equivalent. Without one, ask the same questions in a single
numbered message with lettered options, then wait. The rules are in
`skill/wordmark-domains/references/onboarding.md`, section "How to ask".

### 0. Ask for authorization first

Before running anything, ask question **A0** (`Autonomy`) from
`skill/wordmark-domains/references/onboarding.md`, section "Ask first: how
much may you do yourself?". The answer applies to the whole install and
setup, so it is not asked again during the onboarding:

- **Do it all myself**: you install `uv` if needed, run `./install.sh`,
  verify, save the settings, open the API key pages, and save keys from the
  clipboard. You stop only for the user's answers and for what only they can
  do: signing in, creating accounts, copying a key.
- **Ask before each step**: same steps, each one shown and confirmed
  (`Run it` / `Skip` / `Stop here`).
- **Just show me the commands**: you give each step's commands and wait for
  the user to confirm it is done.

### 1. Check the prerequisites

- You need a terminal. Without one (ChatGPT), point the user to
  `docs/chatgpt.md` and stop here.
- Run `uv --version`. `uv` provides Python 3.11+ on its own. If it is
  missing and the user chose **Do it all**, install it with Homebrew when
  `brew` exists, otherwise with the official installer, and say which one in
  one line. Otherwise ask:

  **I1, single choice.**
  - Header: `Install uv`
  - Question: "uv (the Python package manager this tool needs) is not installed. How should I install it?"
  - Options:
    - `Homebrew (Recommended)`: `brew install uv`. Offer it only if `brew` exists; otherwise drop it and recommend the next one.
    - `Official installer`: `curl -LsSf https://astral.sh/uv/install.sh | sh`, from https://docs.astral.sh/uv/.
    - `I'll install it myself`: give the link and stop until they confirm.

### 2. Install

**I2, single choice.**
- Header: `MCP server`
- Question: "Also register the wordmark-domains MCP server in Claude Code? The skill only needs the command; MCP helps clients that only talk MCP."
- Options:
  - `No, skill + command (Recommended)`: runs `./install.sh`.
  - `Yes, register MCP too`: runs `./install.sh --mcp`.

Run the chosen command from the repository root. If the script warns that
the uv bin folder is not on the PATH, run `uv tool update-shell`. For the
rest of this session, call the command by its full path:
`"$(uv tool dir --bin)/wordmark-domains"`.

### 3. Verify

```bash
wordmark-domains --help                 # must list the search command
uv run --extra dev pytest -q            # optional: offline, about one second
```

If either fails, show the error and stop. Do not start the setup on a
broken install.

### 4. Guide the setup now

**I3, single choice.**
- Header: `Setup`
- Question: "Set up wordmark-domains now? About three minutes: extensions, budget, sale pages, optional API keys."
- Options:
  - `Yes, set up now (Recommended)`: follow the onboarding below.
  - `Later, keep defaults`: skip it. The skill will run the onboarding on its first use; say so.

For "Yes", read `skill/wordmark-domains/references/onboarding.md` and follow
it from step 1, with the autonomy level from A0 (do not ask A0 again). In
order:
- read the status;
- explain in three sentences;
- round 1: extensions, cap per domain, total budget, sale pages;
- round 2: API keys, product;
- save;
- one question per key: under **Do it all**, open the provider page, then
  save the key the user copied with `setup key NAME --from-clipboard`, which
  never shows the key;
- `setup done`.

The skill is not loaded in this session yet: Claude Code and Codex pick it
up on their next start. Run the commands directly.

### 5. Wrap up

Tell the user, briefly:

- what was installed: the command, the skill links in `~/.claude/skills/` and
  `~/.agents/skills/`, and the MCP server if they chose it;
- the saved settings and which price sources are active;
- that Claude Code or Codex must be restarted for the skill to appear;
- a first request to try, e.g. "find names on the theme of the sea with the
  .com and .ai available".

## Rules

- **API keys** never go through the conversation and are never written in
  this repository or in any git repository (the tool refuses). They are not
  repeated, not logged, and not put in a report, a CSV or a memory. They go
  only through `wordmark-domains setup key NAME --from-clipboard` (from the
  user's clipboard, never printed) or `wordmark-domains setup key NAME`
  typed by the user. If a user pastes a key in the chat anyway, save it
  without repeating it, and tell them to regenerate it later.
- **Authorization**: "Do it all" (A0) covers the install and setup steps
  listed here, nothing else. It never overrides your platform's own
  permission prompts.
- **Trademarks** are never checked by this tool. Say so whenever you report
  results.
- **Updates**: every skill in this repository starts with the update check
  (`skill/wordmark-domains-update`): `wordmark-domains update --check --json`,
  and a question only when a new version exists. A new skill must start the
  same way: copy the "Before anything: update check" section of
  `skill/wordmark-domains/SKILL.md`, and add the skill to the loop in
  `install.sh`.
- Do not commit or push unless the user asks.

## If you were asked to update wordmark-domains

Follow `skill/wordmark-domains-update/SKILL.md`. Run
`wordmark-domains update --check --force --json`, ask U1, then run
`wordmark-domains update --json`. That fast-forwards the clone and reruns
`install.sh`; it refuses when the clone has local changes.

## Working on the code

- Tests: `uv run --extra dev pytest -q`. They run offline, on recorded real
  responses. `tests/test_no_secrets.py` must pass: no `.env` file and no key
  value anywhere in the project.
- Layout:
  - `src/wordmark_domains/` holds the package (`cli.py`, `engine.py`,
    `domains.py`, `decide.py`, `report.py`, `dashboard.py` with
    `dashboard.html`, `setup.py`, `mcp_server.py`), with defaults in
    `defaults.yaml`;
  - `skill/wordmark-domains/` holds the main skill, and
    `skill/wordmark-domains-update/` the update check that every skill
    runs first;
  - `docs/chatgpt.md` covers the MCP setup over HTTPS.
- State and decision codes (`GO`, `GO_COND`, `REGISTRABLE`, `EN_VENTE`,
  `PRIS`, `NON_VERIFIE`, `floor`…) are a data contract read by
  `dashboard.html` and other tools. Do not rename them.
