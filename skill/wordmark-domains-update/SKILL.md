---
name: wordmark-domains-update
description: "Checks whether a newer version of wordmark-domains is available on its GitHub repository and, if so, asks the user whether to install it, then installs it. Use when the user asks to update, upgrade or check for updates of wordmark-domains, and at the start of every other wordmark-domains skill, which run this check first. Never blocks the user's request: when offline or not installed from a git clone, carry on silently."
---

# wordmark-domains-update

A quick check that a newer version exists, then one question. It must never
get in the way: if anything fails, drop it and go back to the user's request.
Reply in the user's language.

## 1. Check

```bash
wordmark-domains update --check --json
```

The check fetches from GitHub at most once a day. If the user explicitly
asked to check for updates, add `--force` to fetch now.

Read `status`:

| `status` | What to do |
|---|---|
| `update_available` | go to step 2 |
| `up_to_date`, `snoozed` | nothing; if the user asked for the check, say "up to date" in one line |
| `not_git`, `no_upstream`, `error` | nothing; if the user asked, give the `message` or `fetch_error` in one line |

Also do nothing if `wordmark-domains` is not installed: this skill only
updates an existing install. Run the check once per session at most.

## 2. Ask

If `dirty` is true or `ahead` is above 0, the local checkout has its own
changes and the update cannot be applied automatically. Tell the user in one
sentence (`git pull --rebase` in the repository), then go back to the task
without asking.

Otherwise ask, with your multiple-choice question tool (AskUserQuestion in
Claude Code), or as one short numbered message:

**U1, single choice.**
- Header: `Update`
- Question: "A new version of wordmark-domains is available (<behind> change(s): <the first two or three lines of `changes`>). Install it now?"
- Options:
  - `Install now (Recommended)`: pulls the new version and reinstalls, about 30 seconds.
  - `Show the changes`: list every line of `changes`, then ask again without this option.
  - `Not now`: run `wordmark-domains update --snooze`. This version is not offered again; the next one will be.

If the user already chose an autonomy level ("Ask first" in
`../wordmark-domains/references/onboarding.md`), "Install now" is the
authorization to run the update. Under "Just show me the commands", give
`wordmark-domains update` for the user to run instead.

## 3. Install

```bash
wordmark-domains update --json
```

- `applied: true`: report the change in one line, using `previous` and
  `current` (seven characters each) and `changes`. If `installed` is
  `false`, tell the user to run `./install.sh` in the repository.
- `applied: false`: give the `message` (local changes, no network…) and go
  on with the current version.

The command is updated at once. The skill instructions loaded in this
session are still the old ones: tell the user to restart Claude Code or
Codex when convenient so the skills reload.

Then go back to what the user asked for.

## Without a terminal (ChatGPT, MCP)

The MCP tool `check_update` gives the same status for the machine that runs
the server. The update itself is installed on that machine
(`wordmark-domains update`), then the server is restarted.
