# Where prices come from, and how to read them

## The three cases for a domain

| State | How we know | Price |
|---|---|---|
| **free** (`REGISTRABLE`) | DNS with no name servers, then RDAP 404; confirmed by Dynadot / GoDaddy when a key is set | Porkbun price list or exact registrar price (Dynadot, GoDaddy). .ai is registered for two years minimum: the cost shown covers both years |
| **for sale** (`EN_VENTE`) | marketplace name servers (Afternic, Atom, Spaceship), a redirect to a sale page, text such as "is for sale", or `inventory: PREMIUM` at GoDaddy | read on the sale page (see below); `?` when the page does not show it |
| **taken** (`PRIS`) | name servers of a real site, no sale hint | none; "no hint" does not mean "not for sale" |

## Resale prices: what the number means (`price_kind`)

| `price_kind` | Source | Meaning | Counts as buyable? |
|---|---|---|---|
| `buy_now` | GoDaddy API (`ONE_TIME_PREMIUM_DOMAIN_PURCHASE` fee, official source, takes priority), Afternic lander with `buyNowEnabled`, Atom, Spaceship with a price, asdf.ai "Buy now" | immediate purchase price | yes, under the cap |
| `listing` | JSON-LD or `og:price` tag on a sale page | listed price | yes, under the cap |
| `floor` | Afternic "price request" lander (`minPrice`), Spaceship "make an offer" (`minOfferPrice`) | the seller's **minimum offer**: the real price will be higher and has to be requested | **no** → `GO_COND` (floor under the cap: price on request) |
| `registry` | Porkbun, Dynadot, GoDaddy | registration price | yes |

A floor above the cap closes the door right away; a floor under the cap
means "ask for the price" (Afternic lander: "Get a price in 24 hours"), which
is a human step.

## How pages are read

Afternic/GoDaddy (`forsale.godaddy.com`) and Atom refuse ordinary HTTP
clients and headless Chrome (403, Akamai). The tool reads them with a
browser TLS fingerprint (`curl_cffi`, `Net.request_browser`): one request per
domain, a per-host rate limit (Atom: 3 s, otherwise 429), same cache as the
rest. **This works around anti-bot protection: it depends on the user's
consent, given at onboarding, with regard to those sites' terms of use.** The
official route: the GoDaddy API gives the immediate purchase price of
Afternic listings that can be bought at GoDaddy (most Afternic "Buy now"
listings); for the rest (price request, Atom, Spaceship) it confirms the sale
at best, and Dynadot only confirms free / taken.

Marketplaces with no readable price ("inquire", "request price"):
NameBrokers, DNX, MediaOptions, 4.cn… The price stays `?` → `GO_COND`.

## The budget in the ranking

`domains.max_price_usd` caps each extension; `domains.budget_total_usd` caps
.com + .ai together (when the sum goes over, the .ai is dropped and the .com
kept). The ranking puts first the words whose .com **and** .ai can both be
bought, then sorts by total cost. An unknown price goes last.

## "Price first" mode

When the budget is the hard constraint (e.g. $20,000 for .com + .ai), common
words are almost all out of budget: the .com prices we observed range from
$100,000 to several million, the .ai from $20,000 to $1M. Then:

1. widen the list toward **rarer** words (Zipf 1.5 to 3.0), Latin or Greek
   forms, short compounds — `--no-zipf` turns off the frequency filter;
2. run the search with the budget (`--budget-total`, `--max-price`);
3. keep for the trademark check (by an attorney) only the names whose .com
   or .ai is free or buyable within budget.
