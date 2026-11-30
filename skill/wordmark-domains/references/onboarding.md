# Onboarding: first use

Goal: in two or three minutes, learn what the user wants checked and with
which sources, save it once and for all, then resume their request.
Everything is saved in `~/.config/wordmark-domains/` and applies to every
session (Claude Code, Codex, the MCP server used by ChatGPT).

## When to run it

- `wordmark-domains setup --json` returns `"onboarded": false`: first use;
- or the user asks to reconfigure ("add my Dynadot key", "change my
  budget"). For a single setting, go straight to the matching step (4 or 5)
  without running the whole questionnaire again.

Do not run the onboarding on every request.

## 1. Read the status

```bash
wordmark-domains setup --json        # no terminal: MCP tool setup_status
```

Command missing: the tool is not installed. Tell the user to run
`./install.sh` at the root of the wordmark-domains repository, then stop.

Look at: `api_keys.*.set` (keys already there), `browser_fetch.consent`
(`null` = never asked), `preferences` (current settings).

## 2. Explain in three sentences

- Everything works **without any key**: domain availability (DNS, RDAP),
  detection of domains for sale, registry prices (Porkbun price list).
- Two **optional** keys make prices more reliable: Dynadot (exact registry
  price, premium included, for a free domain) and GoDaddy (official
  confirmation of a sale, "buy now" price of Afternic listings).
- No key gives the price of a "make an offer" listing: it has to be asked
  from the seller.

## 3. Ask the questions, all at once

Use the multiple-choice question tool if there is one (AskUserQuestion in
Claude Code), otherwise a single numbered message. Offer the defaults first.

1. **Extensions**: .com and .ai (default), .com only, or another list.
2. **Budget**: cap per domain for sale (default $5,000); total budget for
   .com + .ai together (none by default).
3. **Protected sale pages** (Afternic/GoDaddy, Atom): these sites block
   bots. The tool can read their price by presenting itself as the Chrome
   browser. This works around their anti-bot protection and may go against
   their terms of use. Accept, or refuse: their prices then stay "?".
4. **API keys to set up now**: none, Dynadot, GoDaddy, or both. Do not offer
   a key that is already set.
5. **Product**, in one sentence (optional): used to drop words that describe
   it.

## 4. Save the preferences

One command, values in YAML:

```bash
wordmark-domains setup set 'domains.priority=[com, ai]' \
  domains.max_price_usd.com=5000 domains.max_price_usd.ai=5000 \
  domains.budget_total_usd=null domains.aftermarket.browser_fetch=false
```

Product, if the user gave one: `'project.field=software that …'`.

Always save `domains.aftermarket.browser_fetch` (true or false): it is the
user's consent and must not be asked again.

## 5. API keys

For each key chosen, give the steps, then how to save it.

- **GoDaddy** (5 minutes): https://developer.godaddy.com/en/personal-access-token,
  sign in, create a token (it starts with `gd_pat_`).
- **Dynadot** (15 minutes, 10 of them waiting): dynadot.com account, menu
  Tools → API; unlock API access; allow the IP address shown by
  `wordmark-domains setup --ip`; copy the Production Key.

Details, common errors and rate limits: `references/api-keys.md`.

**The key must not go through the conversation.** Ask the user to type, in
their own terminal:

```bash
wordmark-domains setup key DYNADOT_API_KEY     # hidden input, written to ~/.config/wordmark-domains/.env
```

If they paste the key in the conversation anyway, save it without repeating
it (`printf '%s\n' '<key>' | wordmark-domains setup key NAME`). Then remind
them to regenerate it once the work is done, since it is now in the history.
Never write a key anywhere but that `.env`: no report, no CSV, no memory, and
never inside a project folder (the tool refuses a folder inside a git
repository).

Then check:

```bash
wordmark-domains apis
```

`OK`: the source works. `ABSENT`: no key. `KO`: the reason is shown. Dynadot
says "invalid key" during the 10-minute propagation, or when the IP is not
allowed. In that case carry on without it and offer to check again later.

## 6. Finish

```bash
wordmark-domains setup done
```

Sum up in three lines: extensions and budget, active price sources, choice
on protected pages. Then resume the original request. If there was no theme
yet, ask for it.

## Without a terminal (ChatGPT, MCP tools)

`setup_status` gives the status of the machine running the server.
Preferences are passed as tool parameters (`tlds`, `max_price_usd`,
`budget_total_usd`). Keys and consent are set on that machine with the
commands above, then the server must be restarted. Never ask for an API key
in ChatGPT.
