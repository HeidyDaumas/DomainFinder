# API keys: what they add, how to enable them

No key is required. Without a key, the tool reads the Porkbun price list
(registry price per extension) and sale pages (resale prices). Keys add
**official confirmations**, exact registry prices and, for GoDaddy, the
immediate purchase price of Afternic listings that can be bought at GoDaddy.
No API gives the price of a "price request" listing or of a sale hosted
elsewhere (Atom, Spaceship, Sedo…).

Check the sources: `wordmark-domains apis`. The command also shows the
public IP address the APIs see.

| Variable | Source | What it adds | What it does not give |
|---|---|---|---|
| — | Porkbun `/pricing/get` | registry price list per extension (no key) | no .fr, no per-domain premium |
| `GODADDY_PAT` | GoDaddy Domains API v3 | free / taken; registry and premium price of a free domain; **immediate purchase price** of an Afternic listing buyable at GoDaddy (`available: true, inventory: PREMIUM`, `ONE_TIME_PREMIUM_DOMAIN_PURCHASE` fee); `available: false, inventory: PREMIUM` = for sale but no direct purchase | price of "price request" / open-offer listings (`registration-quotes` refuses: `UNSUPPORTED_AFTERMARKET_DOMAIN`); sales outside the GoDaddy network |
| `DYNADOT_API_KEY` | Dynadot API v3 | free / taken; exact registration and renewal prices, premium flag | resale prices (a taken domain only returns `Available: no`) |
| `TLDSPY_API_KEY` | TLDSpy | price list from 45 registrars, .fr included (integration not written) | the whole aftermarket |

Variables are read from the environment or from
`~/.config/wordmark-domains/.env`, filled with `wordmark-domains setup key NAME`
(hidden input). Never in the project folder: the tool refuses to write a key
inside a git repository, even in an ignored file.

## GoDaddy — Personal Access Token (5 minutes)

1. Sign in at https://developer.godaddy.com/en/personal-access-token
   (ordinary GoDaddy account; redirects to the GoDaddy sign-in).
2. Create a token ("API Tokens") and copy it: it starts with `gd_pat_`.
3. `wordmark-domains setup key GODADDY_PAT` and paste the token (hidden input).
4. Check: `wordmark-domains apis` → GoDaddy line `OK`.

Observed on 2026-11-30: HTTP 429 above about one request per second (the
tool spaces its calls by 1.5 s). Two answers for a domain on the Afternic
network: `available: true, inventory: PREMIUM` with `prices[0].fees[]` =
immediate purchase price (e.g. nuncio.com: $4,999 fee + $22.99
registration); or `available: false, inventory: PREMIUM` with no price =
for sale with no direct purchase (price request, offer).

## Dynadot — API v3 key (15 minutes, 10 of them propagation)

1. Create an account at dynadot.com, then menu **Tools → API**
   (`https://www.dynadot.com/account/domain/setting/api.html`).
2. Click the link that **unlocks** API access on that page.
3. Enter the **IP address** of the machine that will call the API (the one
   shown by `wordmark-domains apis`), then "Set IP Address". CIDR accepted.
4. Copy the **Production Key** (shared by the Legacy v3 and RESTful v2 APIs).
   The **Secret Key** is only for signing the RESTful API: not needed here.
5. `wordmark-domains setup key DYNADOT_API_KEY`, paste the key, wait **10 minutes**.
6. Check: `wordmark-domains apis`. "invalid key" = step 2 or 3 missing, or
   propagation still running.

"Regular" account: one domain per call, 60 calls per minute. Since the key
travels in the URL, the tool does not cache these responses.

## Porkbun — `checkDomain` (optional)

Keys at https://porkbun.com/account/api (`PORKBUN_API_KEY`,
`PORKBUN_SECRET_KEY`). Gives the availability and the real price, premium
included, of a free domain. Not wired into the tool yet: Dynadot and GoDaddy
cover the need.

## Safety

- Keys only go in `~/.config/wordmark-domains/.env`, outside any repository,
  never in a prompt or a report. A key pasted in a conversation should be
  **revoked and regenerated** once the work is done.
- GoDaddy responses are cached without the authorization header; Dynadot
  responses are not cached at all.
