# wordmark-domains

Find a brand name among common English words (nouns, verbs, adjectives) on a
theme, and see which ones have a **.com** and a **.ai** you can actually buy,
and at what price.

For each word, the tool checks the .com and the .ai:

- **free** at the registry, with the registration price (.ai is registered
  for two years minimum);
- **for sale** on the aftermarket (Afternic/GoDaddy, Atom, Spaceship…), with
  the price when the sale page shows it;
- **taken**, with no sign of a sale.

It then ranks the words: decision (`GO`, `GO_COND`, `DROP`), then the words
whose .com **and** .ai can both be bought, then total price, cheapest first.
A single-file HTML page (`dashboard.html`) lets you filter, sort and rate the
names.

> **AI agents:** to install this repository, follow [AGENTS.md](AGENTS.md).
> It starts by asking the user whether you may do it all yourself. Then it
> covers the install and the setup, with interactive questions at each step.

> **No trademark is checked.** A free domain says nothing about trademarks.
> Before buying, have the shortlist checked (INPI, EUIPO, USPTO) by a
> trademark attorney.

| Platform | How it is used |
|---|---|
| Claude Code | `wordmark-domains` skill + `wordmark-domains` command |
| Codex (CLI, IDE) | same skill (Agent Skills format) + same command |
| ChatGPT | MCP server exposed over HTTPS ([docs/chatgpt.md](docs/chatgpt.md)) |

## Install

Requirements: [`uv`](https://docs.astral.sh/uv/) and Python 3.11 or later.

```bash
./install.sh            # command + skill for Claude Code and Codex
./install.sh --mcp      # also registers the MCP server in Claude Code
```

- `uv tool install --editable .` puts `wordmark-domains` and
  `wordmark-domains-mcp` on your PATH;
- the two skills (`wordmark-domains`, and `wordmark-domains-update`, which
  every skill runs first) are linked into `~/.claude/skills/` (Claude Code)
  and `~/.agents/skills/` (Codex). Existing links with the same names are
  replaced;
- with `--mcp`: `claude mcp add --scope user wordmark-domains -- wordmark-domains mcp`.

Right after the install, run the setup (next section). An agent that
installs the repository does it with you in the same session
([AGENTS.md](AGENTS.md)).

Codex can also use the MCP server, in `~/.codex/config.toml`:

```toml
[mcp_servers.wordmark-domains]
command = "wordmark-domains"
args = ["mcp"]
```

Uninstall: `uv tool uninstall wordmark-domains`, then remove the
`wordmark-domains*` links from the skills folders.

## Onboarding and API keys

On the first request, the skill runs the onboarding
(`skill/wordmark-domains/references/onboarding.md`). It asks for:
- the extensions to check and the budget;
- consent to read protected sale pages;
- optional API keys.

Everything is stored **outside the repository**, in `~/.config/wordmark-domains/`:

| File | Content |
|---|---|
| `config.yaml` | preferences, merged after the defaults (`--config` and command options still win) |
| `.env` | API keys, `chmod 600`, loaded without overriding the environment |

**No API key is required, and none lives in the repository**, not even in a
git-ignored file. The tool refuses to write a key into a folder that sits
inside a git repository, and a test fails if a `.env` file or a key value
appears anywhere in the project. Keys are read from the environment or from
`~/.config/wordmark-domains/.env`.

```bash
wordmark-domains setup                   # status: folder, which keys are set (never their value), preferences
wordmark-domains setup set domains.budget_total_usd=20000 domains.aftermarket.browser_fetch=false
wordmark-domains setup key DYNADOT_API_KEY   # hidden input, in your own terminal
wordmark-domains setup key GODADDY_PAT --from-clipboard   # from the clipboard: never printed, clipboard cleared
wordmark-domains setup --ip              # public IP, to allow on Dynadot
wordmark-domains apis                    # which price sources work
wordmark-domains setup done              # marks the onboarding as done
```

| Key (optional) | Adds |
|---|---|
| `DYNADOT_API_KEY` | exact registration price, premium included, for a free domain |
| `GODADDY_PAT` | official confirmation of a sale, "buy now" price of Afternic listings |

Step-by-step: `skill/wordmark-domains/references/api-keys.md`.

## Usage

With an agent: "find names on the theme of the sea with the .com and .ai
available". The skill generates about 120 words, filters them, runs the
search and summarizes the ranking.

By hand:

```bash
wordmark-domains filter --words words.csv                  # word filters, no network
wordmark-domains search --theme "sea" --words words.csv    # domains, prices, ranking, dashboard
wordmark-domains check ember                               # one word, JSON
wordmark-domains dashboard --run DIR --run DIR --out page.html   # one page for several runs
wordmark-domains config                                    # effective settings
```

For agents: `--json` on `setup`, `filter` and `search` (progress goes to
stderr, stdout only carries the JSON).

`words.csv` format (template: `skill/wordmark-domains/assets/words-template.csv`):

```csv
word,pos,gloss
anvil,noun,metal block a smith hammers on
temper,verb,harden steel by heating and cooling
molten,adjective,melted by heat
```

Useful `search` options: `--tlds com,ai`, `--max-price com=3000`,
`--budget-total 20000` (.com + .ai together; above it, the .ai is dropped),
`--field "software that …"` (drops words that describe the product),
`--no-filter`, `--limit 20` for a trial run.

Time: one to two seconds per word. Responses are cached for 7 days
(`~/.cache/wordmark-domains`), so a rerun costs almost nothing.

## Updates

Every skill starts with an update check. It fetches from GitHub at most once
a day and never blocks a request. When a newer version exists, the agent asks
whether to install it (`skill/wordmark-domains-update`). By hand:

```bash
wordmark-domains update --check     # is there a newer version?
wordmark-domains update             # git pull --ff-only, then ./install.sh
wordmark-domains update --snooze    # do not offer this version again
```

The update refuses to run when your clone has local changes or commits: it
never merges or overwrites anything. Restart Claude Code or Codex afterwards
so the skills reload.

## What a search produces

In `~/wordmark-domains-runs/<theme>-<date>/`:

| File | Content |
|---|---|
| `report.md` | ranking, dropped, filtered, things to check |
| `ranking.csv` | one row per word |
| `words.csv` | words received, kept or filtered, with the reason |
| `results.json` | everything, for another tool |
| `dashboard.html` | standalone page, no server; stars and notes stay in your browser |

## Rules

**Word filters** (free, before any request): a single word in letters a-z,
4 to 9 letters, noun, verb or adjective, usage frequency (Zipf scale,
`wordfreq`) between 2.5 and 4.5. Laudatory adjectives (`smart`, `swift`,
`prime`…) are flagged as descriptive. `--no-filter` turns everything off
except invalid characters and duplicates.

**Domains**: DNS, then RDAP (the registry's official server). When a domain
is taken, the tool looks for a sale hint: marketplace name servers, a
redirect to a sale page, or text such as "is for sale". The patterns were
checked on real cases.

**Prices**:
- Porkbun price list for a free domain, or Dynadot and GoDaddy when a key is
  set;
- otherwise the price read on the sale page. A **floor** (the seller's
  minimum offer) never counts as a purchase price;
- Afternic/GoDaddy and Atom pages block bots. The tool can read them by
  presenting itself as Chrome (`curl_cffi`). This works around anti-bot
  protection and depends on the consent given at onboarding
  (`domains.aftermarket.browser_fetch`).

**Decision**:
- `GO`: the .com can be bought (free, or for sale under the cap, $5,000 by
  default);
- `GO_COND`: the .com is for sale with no readable price or only a floor, or
  the .com is taken but the .ai can be bought;
- `DROP`: neither;
- a descriptive word never goes above `WATCH`.

All settings: [src/wordmark_domains/defaults.yaml](src/wordmark_domains/defaults.yaml).

## Known limits

- A free domain can be "premium" at the registry: higher price, invisible in
  the price list. Dynadot shows it.
- No sale hint does not mean the domain is not for sale.
- No API gives the price of a "make an offer" listing: ask the seller, and
  pay through an escrow service.

## Tests

```bash
uv run --extra dev pytest           # offline, on recorded real responses
```
