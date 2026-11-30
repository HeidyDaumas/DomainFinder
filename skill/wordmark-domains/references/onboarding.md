# Onboarding: first use

Goal: in two or three minutes, learn what the user wants checked and with
which sources, save it once and for all, then resume their request.
Everything is saved in `~/.config/wordmark-domains/` and applies to every
session (Claude Code, Codex, the MCP server used by ChatGPT).

## How to ask

Every decision below is an **interactive question**, written ready to use:
header (12 characters max), question, options, single or multiple choice.

- **With a question tool** (AskUserQuestion in Claude Code, or your
  platform's equivalent), pass the questions as written. One call holds at
  most four questions. Each question has two to four options, and the tool
  adds "Other" (free text) by itself. When an option says "(Recommended)",
  keep it first.
- **Without a question tool**, send the same questions in a single message:
  numbered, options lettered (a, b, c), the default marked. Then wait for the
  answer. Do not ask them one message at a time.

Never decide in the user's place. Do not ask about anything already set
(`api_keys.*.set`, a non-null `browser_fetch.consent`), unless the user asked
to reconfigure it.

## Ask first: how much may you do yourself?

Before anything else (install or onboarding), ask the user how much to
handle without them. Skip this question if they already answered it in this
session, or said so in their request ("do it all", "just show me").

**A0, single choice.**
- Header: `Autonomy`
- Question: "How should I handle the setup? I can run everything myself and only stop for your answers and for what only you can do (create API accounts, copy keys)."
- Options:
  - `Do it all myself (Recommended)`: run every command, open the pages you need, and save keys straight from your clipboard so they never show up in the chat.
  - `Ask before each step`: show each command and wait for your OK before running it.
  - `Just show me the commands`: list the commands; you run them yourself.

What each answer means for you:

- **Do it all**: run the commands without asking again. Still say in one line
  what you are doing ("installing uv with Homebrew", "saving your
  preferences"). Your platform's own permission prompts still apply: never
  work around them. Things only the user can do stay with them: signing in,
  creating accounts, copying a key.
- **Ask before each step**: before each command, show it and ask
  `Run this?` with the options `Run it`, `Skip`, `Stop here`.
- **Just show me**: give the commands in order, one block per step, and
  wait for the user to confirm each step is done.

## When to run it

- `wordmark-domains setup --json` returns `"onboarded": false`: first use;
- or the user asks to reconfigure ("add my Dynadot key", "change my
  budget"). For a single setting, ask only the matching question, then save.

Do not run the onboarding on every request.

## 1. Read the status

```bash
wordmark-domains setup --json        # no terminal: MCP tool setup_status
```

Command missing: the tool is not installed. Tell the user to run
`./install.sh` at the root of the wordmark-domains repository (or install it
for them, see `AGENTS.md`), then come back here.

## 2. Explain in three sentences, before the first question

- Everything works **without any key**: domain availability (DNS, RDAP),
  detection of domains for sale, registry prices (Porkbun price list).
- Two **optional** keys make prices more reliable: Dynadot (exact registry
  price, premium included, for a free domain) and GoDaddy (official
  confirmation of a sale, "buy now" price of Afternic listings).
- No key gives the price of a "make an offer" listing: it has to be asked
  from the seller.

## 3. Round 1: what to check (one call, four questions)

**Q1, single choice.**
- Header: `Extensions`
- Question: "Which domain extensions should each name be checked for?"
- Options:
  - `.com and .ai (Recommended)`: the default; the ranking puts names with both first.
  - `.com only`: faster, cheaper; .ai is ignored.
  - `.com, .ai and .io`: also checks .io.

  "Other" takes a custom list, e.g. `com, ai, co`.

**Q2, single choice.**
- Header: `Cap/domain`
- Question: "Highest price you would pay for one domain sold on the aftermarket?"
- Options:
  - `$5,000 (Recommended)`: the default cap per extension.
  - `$1,000`: small budget; most resale .com will be out.
  - `$20,000`: room for premium resale names.

  "Other" takes a custom amount.

**Q3, single choice.**
- Header: `Total`
- Question: "Total budget for the .com and the .ai together?"
- Options:
  - `No total budget (Recommended)`: only the per-domain cap applies.
  - `$10,000`: if .com + .ai go over it, the .ai is dropped and the .com kept.
  - `$20,000`: same rule, higher ceiling.

  "Other" takes a custom amount.

**Q4, single choice.** No option is recommended: this is the user's call.
- Header: `Sale pages`
- Question: "Afternic/GoDaddy and Atom block bots on their sale pages. The tool can read their prices by presenting itself as Chrome, which works around their anti-bot protection and may go against their terms of use. Allow it?"
- Options:
  - `Yes, read their prices`: prices from those sites are shown when the page displays them.
  - `No, keep prices as ?`: the sale is still detected; the price stays unknown.

## 4. Round 2: keys and product (one call, two questions)

**Q5, multiple choice.** Skip it when both keys are already set.
- Header: `API keys`
- Question: "Which optional API keys do you want to set up now?"
- Options:
  - `Dynadot (15 min)`: exact registry price, premium included, for free domains.
  - `GoDaddy (5 min)`: official confirmation of sales, "buy now" price of Afternic listings.
  - `None for now`: everything still works; keys can be added later.

  "None for now" wins over the others if both are picked.

**Q6, single choice.**
- Header: `Product`
- Question: "Do you want to say what the name is for? It is used to drop words that describe the product."
- Options:
  - `Skip (Recommended)`: no product; descriptiveness is not tested.
  - `Yes, I'll describe it`: then ask for one sentence in the conversation.

  "Other" takes the sentence directly.

## 5. Save the preferences

One command, built from the answers, values in YAML:

```bash
wordmark-domains setup set 'domains.priority=[com, ai]' \
  domains.max_price_usd.com=5000 domains.max_price_usd.ai=5000 \
  domains.budget_total_usd=null domains.aftermarket.browser_fetch=false
```

Apply the Q2 cap to every extension from Q1. Add
`'project.field=<sentence>'` if the user described the product. Always save
`domains.aftermarket.browser_fetch` (true for "Yes", false for "No"): it is
the user's consent and must not be asked again.

## 6. Each API key chosen in Q5

Give the steps for that key (`references/api-keys.md` has the details and
common errors). If the user chose **Do it all** (A0), open the page for them
(`open <url>` on macOS, `xdg-open <url>` on Linux) and, for Dynadot, run
`wordmark-domains setup --ip` and show the IP to allow.

- **GoDaddy** (5 minutes): https://developer.godaddy.com/en/personal-access-token,
  sign in, create a token (it starts with `gd_pat_`).
- **Dynadot** (15 minutes, 10 of them waiting): https://www.dynadot.com/account/domain/setting/api.html
  (Tools → API). Unlock API access, allow the IP address, then copy the
  Production Key.

**The key must not go through the conversation.** There are two ways to save
it, and neither shows the key:

- the user **copies the key**, and you run
  `wordmark-domains setup key NAME --from-clipboard`. The value goes from the
  clipboard to `~/.config/wordmark-domains/.env`, is never printed, and the
  clipboard is cleared. Content that cannot be the key (several lines,
  spaces, wrong prefix) is refused;
- or the user types `wordmark-domains setup key NAME` in their own terminal
  (hidden input).

Then ask:

**Q7 (one per key), single choice.**
- Header: `Dynadot key` (or `GoDaddy key`)
- Question: "Copy the key, then tell me how you want it saved."
- Options:
  - `Copied, save it (Recommended)`: run `wordmark-domains setup key NAME --from-clipboard`, then `wordmark-domains apis`. Offer this only under **Do it all** or **Ask before each step**.
  - `I typed it in my terminal`: run `wordmark-domains apis`.
  - `Skip for now`: carry on without it.
  - `I'm stuck`: show the common errors from `references/api-keys.md`.

`apis` results: `OK` = works. `ABSENT` = not saved yet. `KO` = the reason is
shown. Dynadot says "invalid key" during its 10-minute propagation, or when
the IP is not allowed; then carry on and offer to check again later.

If the user pastes a key in the conversation anyway, save it without
repeating it (`printf '%s\n' '<key>' | wordmark-domains setup key NAME`), and
tell them to regenerate it once the work is done. Never write a key anywhere
but that `.env`. That means no report, no CSV, no memory, and never inside a
project folder (the tool refuses a folder inside a git repository).

## 7. Finish

```bash
wordmark-domains setup done
```

Sum up in three lines: extensions and budget, active price sources, choice
on protected pages. Then, if the user's original request had no theme yet,
ask:

**Q8, single choice.**
- Header: `First run`
- Question: "Run a first search now?"
- Options:
  - `Yes, I'll give a theme`: the theme comes through "Other", or ask for it.
  - `Not now`: stop here.

Otherwise resume the original request directly.

## Without a terminal (ChatGPT, MCP tools)

`setup_status` gives the status of the machine running the server. Ask Q1 to
Q3 and Q6 the same way, and pass the answers as tool parameters (`tlds`,
`max_price_usd`, `budget_total_usd`, `field`). The consent (Q4) and the keys
(Q5) are set on that machine with the commands above, then the server must
be restarted. Never ask for an API key in ChatGPT.
