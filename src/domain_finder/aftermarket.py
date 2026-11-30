"""Aftermarket prices: sale pages behind Akamai or Cloudflare.

Afternic/GoDaddy (forsale.godaddy.com) and Atom refuse ordinary HTTP clients
(403, even headless Chrome) but accept a browser TLS fingerprint, so we go
through `curl_cffi` when it is installed. A Chrome fingerprint works around
their anti-bot protection, so domains.py only uses it with the user's consent
(domains.aftermarket.browser_fetch). Without curl_cffi the price stays
unknown. It is never guessed.

Afternic: the HTML embeds the lander JSON. If `domainData.buyNowEnabled`,
`buyNowPrice` is the "buy now" price. Otherwise `minPrice` is the price shown
(price-request template: the lowest price the seller agrees to show).
`landerSettings.goValue.price` is the GoDaddy estimate (GoValue) in
micro-dollars: a reference point, not a sale price.
Atom and Spaceship publish the price as JSON-LD, read by `domains.extract_price`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .net import Net, Response

AFTERNIC_HOST = "forsale.godaddy.com"
ATOM_HOST = "www.atom.com"
HEADERS = {"Accept-Language": "en-US,en;q=0.9"}
MIN_INTERVAL_S = 1.0
MIN_INTERVAL_BY_HOST = {ATOM_HOST: 3.0}      # Atom answers 429 above roughly one request every 3 s

_DOMAIN_DATA = re.compile(r'"domainData":\s*\{')
_SPACESHIP_MIN_OFFER = re.compile(r"minOfferPrice:\s*parseFloat\('(\d+(?:\.\d+)?)'\)")
_OG_PRICE = re.compile(r'property="og:price:amount"\s+content="(\d+(?:\.\d+)?)"'
                       r'|content="(\d+(?:\.\d+)?)"\s+property="og:price:amount"')
_BUY_NOW_TEXT = re.compile(r"(?i)\bbuy (?:it )?now\b[^$]{0,60}?\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?")
_TAGS = re.compile(r"<[^>]+>")
_GOVALUE = re.compile(r'"goValue":\{"price":(\d+)\}')
_TEMPLATE = re.compile(r'"landerTemplate":"([A-Z_]+)"')


def available() -> bool:
    try:
        import curl_cffi  # noqa: F401
    except ImportError:
        return False
    return True


def sale_page_url(domain: str, venue: str | None, fallback: str | None) -> str | None:
    """Canonical URL of the sale page, based on the marketplace detected."""
    if venue == "godaddy-afternic":
        return f"https://{AFTERNIC_HOST}/forsale/{domain}?locale=en-US"
    if venue == "atom":
        return f"https://{ATOM_HOST}/name/{domain}"
    return fallback


def fetch(net: Net, url: str, *, ttl: float | None = None) -> Response:
    """Re-read a sale page with a browser fingerprint (Net.request_browser).
    A Net without that capability (tests) returns an error, never a 200."""
    browser = getattr(net, "request_browser", None)
    if browser is None:
        return Response(status=None, url=url, error="browser fetch unavailable")
    host = url.split("/")[2] if "//" in url else ""
    return browser(url, ttl=ttl, min_interval=MIN_INTERVAL_BY_HOST.get(host, MIN_INTERVAL_S))


@dataclass
class Quote:
    price: float | None            # USD
    kind: str | None               # buy_now | min_price
    currency: str = "USD"
    appraisal: float | None = None  # GoValue, USD: a reference point only
    template: str | None = None
    note: str | None = None


def _balanced_object(text: str, start: int) -> str | None:
    """JSON object starting at the brace at `start`, nested braces and
    escaped strings included. None if the object is not closed."""
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def parse_afternic(html: str) -> Quote | None:
    """Price read from the embedded JSON of an Afternic/GoDaddy lander. None
    if the page is not an Afternic lander."""
    m = _DOMAIN_DATA.search(html)
    if not m:
        return None
    raw = _balanced_object(html, m.end() - 1)
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    appraisal = int(g.group(1)) / 1_000_000 if (g := _GOVALUE.search(html)) else None
    template = t.group(1) if (t := _TEMPLATE.search(html)) else None
    display = str(data.get("buyNowPriceDisplay") or data.get("minPriceDisplay") or "")
    currency = "EUR" if "€" in display else "USD"

    buy_now = float(data.get("buyNowPrice") or 0)
    min_price = float(data.get("minPrice") or 0)
    if data.get("buyNowEnabled") and buy_now > 0:
        price, kind, label = buy_now, "buy_now", 'Afternic "buy now" price'
    elif min_price > 0:
        price, kind, label = min_price, "min_price", "Afternic displayed price (minPrice, price request)"
    else:
        price, kind, label = None, None, "Afternic lander with no public price (open offer)"
    note = label
    if appraisal is not None:
        note += f"; GoValue estimate ${appraisal:,.0f}"
    if currency != "USD":
        note += f"; displayed currency {currency}"
    return Quote(price=price, kind=kind, currency=currency, appraisal=appraisal,
                 template=template, note=note)


def extract_secondary(html: str) -> tuple[float | None, str | None]:
    """Price read from a sale page that has neither JSON-LD nor "Buy now … $X"
    in running text (see domains.extract_price). Returns (USD price, kind):
    - "Buy now" followed by the price in separate tags (asdf.ai) → listing;
    - Spaceship in "make an offer" mode: `minOfferPrice` → floor, the seller's
      minimum offer, not a purchase price;
    - Open Graph tag `og:price:amount` → listing (last resort: sometimes
      stale compared with the price shown).
    """
    text = _TAGS.sub(" ", html)
    if m := _BUY_NOW_TEXT.search(text):
        return float(m.group(1).replace(",", "")), "listing"
    if m := _SPACESHIP_MIN_OFFER.search(html):
        return float(m.group(1)), "floor"
    if m := _OG_PRICE.search(html):
        return float(m.group(1) or m.group(2)), "listing"
    return None, None
