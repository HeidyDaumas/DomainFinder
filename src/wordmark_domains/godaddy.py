"""Official GoDaddy prices: Domains API v3, `GET /v3/domains/check-availability`.

Three inventories in the response: `REGISTRY` (registry price), `REGISTRY_PREMIUM`
(registry premium) and `PREMIUM` (GoDaddy/Afternic aftermarket: "buy now" price
plus a `ONE_TIME_PREMIUM_DOMAIN_PURCHASE` fee). It is the only official source
for the price of a domain for sale on Afternic. When it answers, it replaces
the floor read from the lander.

Needs a Personal Access Token (developer.godaddy.com → "API Tokens"), read from
the GODADDY_PAT environment variable. No token: no call.
Amounts are in minor units (USD: cents): "value 919" = $9.19.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlencode

from .net import Net

API = "https://api.godaddy.com/v3/domains/check-availability"
ENV_TOKEN = "GODADDY_PAT"
MINOR_UNITS = {"JPY": 1, "KRW": 1}      # ISO 4217: 0 decimals; everything else 2


def token() -> str | None:
    return os.environ.get(ENV_TOKEN) or None


def money(obj: dict | None) -> tuple[float | None, str | None]:
    if not obj or obj.get("value") is None:
        return None, None
    cur = str(obj.get("currencyCode") or "USD")
    return round(float(obj["value"]) / MINOR_UNITS.get(cur, 100), 2), cur


@dataclass
class Availability:
    domain: str
    available: bool | None
    definitive: bool | None
    inventory: str | None          # REGISTRY | REGISTRY_PREMIUM | PREMIUM | None
    price_year1: float | None      # period-1 price + premium fees, in `currency`
    renewal: float | None
    fees: float
    currency: str | None
    error: str | None = None

    @property
    def kind(self) -> str | None:
        """Price kind, as in DomainResult.price_kind."""
        if self.price_year1 is None:
            return None
        return "buy_now" if self.inventory == "PREMIUM" else "registry"


def parse(domain: str, data: dict) -> Availability:
    if "error" in data and data["error"]:
        err = data["error"]
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error=f"{err.get('name')}: {err.get('message')}")
    prices = sorted(data.get("prices") or [], key=lambda p: int(p.get("period") or 99))
    first = prices[0] if prices else None
    price, cur = money(first.get("price")) if first else (None, None)
    renewal, _ = money(first.get("renewalPrice")) if first else (None, None)
    fees = 0.0
    # Real shape (2026-11-30): {"fee": {"currencyCode": "USD", "value": 499900},
    # "type": "ONE_TIME_PREMIUM_DOMAIN_PURCHASE"}. The "buy now" price of an
    # Afternic listing that can be bought at GoDaddy is this fee, not `price`
    # (which is only the year-1 registration, about $23).
    for fee in (first.get("fees") or []) if first else []:
        amount, _ = money(fee.get("fee") or fee.get("price") or fee.get("amount") or fee)
        fees += amount or 0.0
    total = None if price is None else round(price + fees, 2)
    return Availability(domain=data.get("domain") or domain, available=data.get("available"),
                        definitive=data.get("definitive"), inventory=data.get("inventory"),
                        price_year1=total, renewal=renewal if renewal is not None else price,
                        fees=round(fees, 2), currency=cur)


def check(net: Net, domain: str, *, pat: str | None = None, optimize: str = "ACCURACY") -> Availability | None:
    """None if there is no token. The response is cached by Net (the
    Authorization header is not part of the cache key or the cache file)."""
    pat = pat or token()
    if not pat:
        return None
    net.limiter.set_interval("api.godaddy.com", 1.5)          # 429s seen at 1 request/s with 4 threads
    url = f"{API}?{urlencode({'domain': domain, 'optimizeFor': optimize})}"
    resp = net.request(url, headers={"Authorization": f"Bearer {pat}", "Accept": "application/json"},
                       cache_statuses=(200,))
    if resp.status == 429:
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error="GoDaddy: rate limited (HTTP 429), try again later")
    if resp.status in (401, 403):
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error=f"GoDaddy: token refused (HTTP {resp.status}), expired or revoked?")
    if resp.status != 200:
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error=resp.error or f"GoDaddy HTTP {resp.status}")
    try:
        data = resp.json()
    except ValueError:
        return Availability(domain, None, None, None, None, None, 0.0, None, error="GoDaddy: response is not JSON")
    return parse(domain, data)
