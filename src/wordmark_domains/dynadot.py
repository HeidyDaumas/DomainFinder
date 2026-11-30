"""Dynadot: API v3 (`api3.json`, key only), `search` command with prices.

Dynadot is a registrar and a marketplace, and a partner of the Afternic
network: its search shows premium prices and, in some cases, aftermarket
prices. The `Price` field is text ("77.00 in USD", "44.00 in USD and domain
is not premium"). We extract the amount and the currency, and keep the raw
text for review. "Regular" account: 1 domain per call, 60 calls per minute.
Key: Dynadot account → Tools → API, variable DYNADOT_API_KEY.
No key: no call.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from urllib.parse import urlencode

from .net import Net

API = "https://api.dynadot.com/api3.json"
HOST = "api.dynadot.com"
ENV_KEY = "DYNADOT_API_KEY"
# Formats seen on 2026-11-30: "Registration Price: 11.62 in USD and Renewal
# price: 11.62 in USD and Domain is not a Premium Domain"; documentation:
# "77.00 in USD", "44.00 in USD and domain is not premium".
_PRICE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:in\s+)?([A-Z]{3})")
_REG = re.compile(r"(?i)registration price:\s*(\d[\d,]*(?:\.\d+)?)\s*in\s*([A-Z]{3})")
_REN = re.compile(r"(?i)renewal price:\s*(\d[\d,]*(?:\.\d+)?)\s*in\s*([A-Z]{3})")


def key() -> str | None:
    return os.environ.get(ENV_KEY) or None


@dataclass
class SearchResult:
    domain: str
    available: bool | None         # None = unusable response
    price: float | None            # registration price (1 year) in `currency`
    currency: str | None
    premium: bool | None           # True if the text does not say "not premium" and a price is present
    raw_price: str | None
    renewal: float | None = None
    error: str | None = None


def parse(domain: str, data: dict) -> SearchResult:
    body = data.get("SearchResponse") or data
    if str(body.get("ResponseCode", body.get("SuccessCode", "0"))) not in ("0", "success"):
        return SearchResult(domain, None, None, None, None, None,
                            error=str(body.get("Error") or body.get("Status") or "Dynadot: failed"))
    results = body.get("SearchResults") or []
    if not results:
        return SearchResult(domain, None, None, None, None, None, error="Dynadot: no result")
    r = results[0]
    if str(r.get("Status", "success")).lower() not in ("success", "0"):
        return SearchResult(domain, None, None, None, None, None, error=str(r.get("Error") or r.get("Status")))
    avail = str(r.get("Available", "")).lower()
    available = True if avail == "yes" else False if avail == "no" else None
    raw = str(r.get("Price")) if r.get("Price") is not None else None
    price = cur = renewal = None
    if raw:
        if m := _REG.search(raw):
            price, cur = float(m.group(1).replace(",", "")), m.group(2)
        elif m := _PRICE.search(raw):
            price, cur = float(m.group(1).replace(",", "")), m.group(2)
        if m := _REN.search(raw):
            renewal = float(m.group(1).replace(",", ""))
    low = (raw or "").lower()
    premium = None if price is None else not ("not premium" in low or "not a premium" in low)
    return SearchResult(r.get("DomainName") or domain, available, price, cur, premium, raw, renewal)


def search(net: Net, domain: str, *, api_key: str | None = None, currency: str = "USD") -> SearchResult | None:
    """None if there is no key. The key travels in the URL (format required by
    Dynadot), so Net does NOT cache the response (cache=False): the key must
    not be written to disk."""
    api_key = api_key or key()
    if not api_key:
        return None
    net.limiter.set_interval(HOST, 1.1)             # regular account: 1 request/s
    url = f"{API}?{urlencode({'key': api_key, 'command': 'search', 'domain0': domain, 'show_price': '1', 'currency': currency})}"
    resp = net.request(url, cache=False, headers={"Accept": "application/json"})
    if resp.status != 200:
        return SearchResult(domain, None, None, None, None, None, error=resp.error or f"Dynadot HTTP {resp.status}")
    try:
        data = resp.json()
    except ValueError:
        return SearchResult(domain, None, None, None, None, None, error="Dynadot: response is not JSON")
    return parse(domain, data)
