---
name: wordmark-domains
description: "Suggests about a hundred brand names drawn from common English words (nouns, verbs, adjectives) on any theme, checks each word's .com and .ai (free at the registry, for sale on the aftermarket, price), ranks them from cheapest to most expensive and opens an HTML page to browse the results. Checks NO trademark. Use this skill when the user wants name ideas with available domains, asks whether word.com or word.ai is free or for sale and at what price, or wants a shortlist of domains within a budget, in any language. Examples: \"find names on the theme of the sea with the .com and .ai available\", \"which astronomy words have a .com under $3,000?\", \"how much is ember.ai?\", « trouve des noms sur le thème de la mer avec le .com et le .ai dispo »."
---

# wordmark-domains

You suggest about a hundred names drawn from common English words on a
theme. The `wordmark-domains` command checks their domains and prices, then
ranks them. Your job: pick good words, run the search, then report the
result honestly, dashboard included. **No trademark is checked**: say so
every time you report. If the user talks about filing a trademark, tell them
this skill does not cover it.

Reply in the user's language.

## Before anything: update check

Once per session, before step 0, run `wordmark-domains update --check --json`
(it fetches at most once a day). Only if `status` is `update_available`,
follow `../wordmark-domains-update/SKILL.md`: it asks the user whether to
install the new version. Any other status, a failure, or a missing command:
carry on silently.

## 0. First use: onboarding

Run `wordmark-domains setup --json` (no terminal: MCP tool `setup_status`).
If `onboarded` is `false`, or the user asks to reconfigure, follow
`references/onboarding.md`: extensions, budget, consent for protected sale
pages, optional API keys. Then resume their request. If onboarding is
already done, move on without asking anything again.

## 1. What you need

- **Theme** (required): a semantic field, e.g. "forge", "sea".
- **Budget** (optional): cap per domain (`--max-price com=3000`) or total for
  .com + .ai (`--budget-total 20000`). Default: the onboarding value,
  otherwise $5,000 per domain.
- **Extensions**: those from onboarding, otherwise .com and .ai (`--tlds com,ai`).
- **Product** (optional): what the brand will be for (`--field`). It is used
  to drop words that describe the product.

Onboarding settings apply automatically; anything stated in the request
overrides them for this search, through the options. Do not ask questions if
the theme is clear: go ahead.

## 2. Check the tool is there

- With a terminal (Claude Code, Codex): `wordmark-domains --help`. If it is
  missing, tell the user to run `./install.sh` at the root of the
  wordmark-domains repository, then stop.
- Without a terminal (ChatGPT): MCP tools `setup_status`, `filter_words`,
  `start_domain_search`, `get_screening`, `check_word` (section 7).

For a single domain ("how much is ember.ai?"): `wordmark-domains check
ember`, or the MCP tool `check_word`. Skip steps 3 to 5.

## 3. Generate the words

Write about **120 candidates** to a CSV (`word,pos,gloss`, template:
`assets/words-template.csv`). Read `references/generating-words.md` before
the first generation. The essentials:

- a single English word, 4 to 9 letters, lowercase;
- nouns, verbs and adjectives, roughly 45 / 30 / 25;
- words people know without being bland: Zipf frequency 2.5 to 3.5
  preferably. The more common a word, the more its .com costs;
- no negative meaning in English or French, no laudatory word, no word worn
  out by tech brands.

**Tight budget** (under $20,000 for .com + .ai): common words are almost all
out of budget. Aim rarer (Zipf 1.5 to 3.0), add Latin or Greek forms, and run
the search with `--no-zipf`.

## 4. Filter, then search

```bash
wordmark-domains filter --words words.csv --json      # free, no network
```

Replace rejected words (`rejected` field) with other words on the same
theme, two rounds at most, then:

```bash
wordmark-domains search --theme "<theme>" --words words.csv --json \
  [--budget-total 20000] [--max-price com=5000] [--tlds com,ai]
```

With `--json`, stdout only carries the summary: `output_dir`, `dashboard`,
`report`, `counts`, `ranking` (the top words with, for each domain, its
state, cost, price kind and marketplace). Progress goes to stderr. Allow one
to two seconds per word. Responses stay cached for 7 days, so a rerun is
almost instant.

## 5. Open the dashboard

`dashboard.html` is a standalone page, no server needed: open it (`open
<path>` on macOS) or give its path. To combine several searches:

```bash
wordmark-domains dashboard --run <dir1> --run <dir2> --out shortlist.html
```

## 6. Report

1. **The ranking**: the top 10 to 15 words in a table (word, part of speech,
   decision, .com, .ai, total cost), numbers taken from the JSON summary.
2. **The tally**: words received, filtered, ranked, dropped. Most .com being
   taken or very expensive is normal: say it plainly.
3. **Prices, to read with care**:
   - "free" = standard registry price, a premium price is still possible;
     .ai is registered for two years minimum and the cost shown covers both;
   - "for sale" with a purchase price = the listed price, not guaranteed:
     pay through an escrow service;
   - **"floor"** (`price_kind = floor`) = the seller's minimum offer; the
     real price will be higher. Never counted as buyable;
   - "?" = price on request from the seller.
4. **What was not checked**: trademarks. Recommend having the shortlist
   checked (INPI, EUIPO, USPTO) by a trademark attorney before any purchase.
5. The path to `dashboard.html`.

Never say a name is "available" without saying what: ".com free at the
registry", ".ai for sale at $X". A free domain says nothing about
trademarks.

## 7. Without a terminal: MCP tools (ChatGPT)

1. `setup_status` on first use (step 0).
2. `filter_words(words=[{word, pos, gloss}, …])`: replace rejected words.
3. `start_domain_search(theme, words, tlds?, max_price_usd?, budget_total_usd?, field?)`
   returns a `job_id` and an estimated duration.
4. `get_screening(job_id)` every 30 seconds until `status = "done"`. You get
   `ranking`, `report_markdown` and the `dashboard` path. Report as in
   section 6.

## What the tool decides

- `GO`: the .com can be bought (free, or for sale under the cap with a real price).
- `GO_COND`: the .com is for sale with no readable price or only a floor, or
  the .com is taken but the .ai can be bought.
- `WATCH`: a word that describes the product (when `--field` is given).
- `DROP`: neither the .com nor the .ai can be bought.
- `PENDING`: a source did not answer; rerun later.

The ranking puts first the words whose .com **and** .ai can both be bought,
then sorts by total cost. Settings: `wordmark-domains config`.

## References

- `references/onboarding.md`: first use, questions, keys, consent.
- `references/generating-words.md`: picking good words.
- `references/prices.md`: where prices come from, purchase price vs floor.
- `references/api-keys.md`: enabling Dynadot and GoDaddy, key safety.
