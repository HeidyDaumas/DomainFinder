"""Domains: availability (DNS + RDAP), sale hints, prices.

Golden rule: a status we do not know stays unknown (None). A network error is
never "free", and "no sale hint" never means "not for sale".
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

from . import aftermarket, dynadot, godaddy
from .net import Net

IANA_BOOTSTRAP = "https://data.iana.org/rdap/dns.json"
PORKBUN_PRICING = "https://api.porkbun.com/api/json/v3/pricing/get"
DAY = 86400


@dataclass
class DomainResult:
    domain: str
    tld: str
    available: int | None = None        # 1 free | 0 taken | None unknown
    method: str = "error"               # dns | rdap | error
    nameservers: list[str] = field(default_factory=list)
    raw_status: str | None = None
    for_sale: int | None = None         # 1 hint | 0 no hint | None not tested
    sale_venue: str | None = None
    sale_url: str | None = None
    price_year1: float | None = None    # USD; registry price (minimum term included) or sale price
    renewal: float | None = None
    price_source: str | None = None     # grid | listing_page | afternic_lander
    price_kind: str | None = None       # registry | buy_now | listing | floor (minimum offer: not a purchase price)
    note: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class Domains:
    def __init__(self, net: Net, cfg: dict) -> None:
        self.net = net
        self.cfg = cfg["domains"]
        self._bootstrap: dict[str, str] | None = None
        self._grid: dict | None = None

    # ------------------------------------------------------------ RDAP
    def rdap_base(self, tld: str) -> str | None:
        overrides = self.cfg.get("rdap_overrides") or {}
        if tld in overrides:
            return overrides[tld]
        if self._bootstrap is None:
            resp = self.net.request(IANA_BOOTSTRAP, ttl=DAY, cache_statuses=(200,))
            self._bootstrap = {}
            if resp.status == 200:
                for tlds, urls in resp.json().get("services", []):
                    for t in tlds:
                        self._bootstrap[t.lower()] = urls[0]
        return self._bootstrap.get(tld)

    def _rdap(self, domain: str, tld: str) -> tuple[int | None, str | None, str | None]:
        base = self.rdap_base(tld)
        if not base:
            return None, None, f"no known RDAP server for .{tld}"
        resp = self.net.request(base.rstrip("/") + f"/domain/{domain}",
                                headers={"Accept": "application/rdap+json"})
        if resp.status == 404:
            return 1, None, None
        if resp.status == 200:
            try:
                status = ",".join(resp.json().get("status", []))
            except ValueError:
                status = None
            return 0, status, None
        return None, None, resp.error or f"RDAP HTTP {resp.status}"

    # ---------------------------------------------------------- prices
    def grid(self) -> dict:
        if self._grid is None:
            resp = self.net.request(PORKBUN_PRICING, method="POST", json_body={},
                                    ttl=DAY, cache_statuses=(200,))
            self._grid = {}
            if resp.status == 200:
                try:
                    self._grid = resp.json().get("pricing", {})
                except ValueError:
                    pass
        return self._grid

    def registry_price(self, tld: str) -> tuple[float | None, float | None]:
        row = self.grid().get(tld)
        if not row:
            return None, None
        try:
            reg, ren = float(row["registration"]), float(row["renewal"])
        except (KeyError, TypeError, ValueError):
            return None, None
        years = int((self.cfg.get("min_years") or {}).get(tld, 1))
        return round(reg * years, 2), ren

    # ------------------------------------------------------- aftermarket
    def detect_sale(self, r: DomainResult) -> None:
        am = self.cfg.get("aftermarket") or {}
        for suffix, venue in (am.get("ns_patterns") or {}).items():
            if any(ns == suffix or ns.endswith("." + suffix) for ns in r.nameservers):
                r.for_sale, r.sale_venue = 1, venue
                break

        page = self.net.request(f"http://{r.domain}", cache_statuses=(200, 403, 404))
        # Afternic/GoDaddy: the home page is only a JS redirect to /lander
        if page.status == 200 and re.search(r"location\.href\s*=\s*[\"']/lander", page.text):
            page = self.net.request(f"http://{r.domain}/lander", cache_statuses=(200, 403, 404))
        if page.status is None:
            if r.for_sale is None:
                r.note = f"home page unreachable ({page.error})"
            return

        host = (urlsplit(page.url).hostname or "").lower()
        for sale_host, venue in (am.get("sale_hosts") or {}).items():
            if host == sale_host or host.endswith("." + sale_host):
                r.for_sale, r.sale_venue, r.sale_url = 1, r.sale_venue or venue, page.url
                break

        text = page.text.lower()
        if page.status == 200 and any(m in text for m in am.get("page_markers") or []):
            if r.for_sale != 1:
                r.note = "text sale hint only: confirm on the page"
            r.for_sale = 1
            r.sale_url = r.sale_url or page.url

        if r.for_sale == 1:
            price = extract_price(page.text) if page.status == 200 else None
            source, kind = "listing_page", "listing"
            if price is None and page.status == 200:
                price, kind = aftermarket.extract_secondary(page.text)
            if price is None:
                price, source, kind = self.aftermarket_price(r, page.url)
            if price is not None:
                r.price_year1, r.price_source, r.price_kind = price, source, kind
                r.renewal = self.registry_price(r.tld)[1]
            elif r.note is None:
                r.note = "for sale, price not shown or unreadable without a browser"

        elif r.for_sale is None:
            r.for_sale = 0

    def aftermarket_price(self, r: DomainResult, page_url: str) -> tuple[float | None, str | None, str | None]:
        """Re-read the sale page with a browser fingerprint (aftermarket.py):
        Afternic lander (embedded JSON) or JSON-LD (Atom, Spaceship).
        Returns (price, source, kind). Kind `floor` = the seller's minimum offer
        (price-request lander): a floor, never a purchase price."""
        if (self.cfg.get("aftermarket") or {}).get("browser_fetch", True) is False:
            # declined at onboarding: no fetch with a browser fingerprint
            if r.note is None:
                r.note = "price not read: sale page fetching is disabled (wordmark-domains setup)"
            return None, None, None
        url = aftermarket.sale_page_url(r.domain, r.sale_venue, r.sale_url or page_url)
        if not url:
            return None, None, None
        resp = aftermarket.fetch(self.net, url)
        if resp.status != 200:
            if resp.status is not None and r.note is None:
                r.note = f"sale page not read (HTTP {resp.status})"
            return None, None, None
        if (q := aftermarket.parse_afternic(resp.text)) is not None:
            r.sale_url, r.note = resp.url, q.note
            if q.price is None:
                return None, None, None
            return q.price, "afternic_lander", ("buy_now" if q.kind == "buy_now" else "floor")
        price, kind = extract_price(resp.text), "listing"
        if price is None:
            price, kind = aftermarket.extract_secondary(resp.text)
        if price is not None:
            r.sale_url = resp.url
            return price, "listing_page", kind
        return None, None, None

    # --------------------------------------------------------- entry point
    def check(self, domain: str, *, sale: bool = True) -> DomainResult:
        tld = domain.rsplit(".", 1)[-1].lower()
        r = DomainResult(domain=domain, tld=tld)
        ns = self.net.nameservers(domain)
        if ns:
            r.available, r.method, r.nameservers = 0, "dns", ns
        else:
            available, status, error = self._rdap(domain, tld)
            r.available, r.raw_status, r.error = available, status, error
            r.method = "rdap" if available is not None else "error"
            if ns is None and available is None:
                r.error = (r.error or "") + "; no DNS answer"

        if r.available == 1:
            r.price_year1, r.renewal = self.registry_price(tld)
            r.price_source = "grid" if r.price_year1 is not None else None
            r.price_kind = "registry" if r.price_year1 is not None else None
            r.note = "standard registry price; a premium price is still possible (not checked)"
        elif r.available == 0 and sale and tld in set(self.cfg.get("priority") or []):
            self.detect_sale(r)
        if tld in set(self.cfg.get("priority") or []):
            self.dynadot_enrich(r)
            self.godaddy_enrich(r)
        return r

    def dynadot_enrich(self, r: DomainResult) -> None:
        """Dynadot (DYNADOT_API_KEY): on a free domain, the exact registration
        and renewal price, premium included. More precise than the Porkbun
        grid. On a taken domain, Dynadot only says "no" (no aftermarket price;
        checked on 2026-11-30)."""
        if r.available != 1:
            return
        d = dynadot.search(self.net, r.domain)
        if d is None or d.error or d.available is None:
            return
        if d.available is False:
            r.available, r.method = None, "error"
            r.error = "RDAP says free, Dynadot says taken: status uncertain, confirm with a registrar"
            r.price_year1 = r.renewal = r.price_source = r.price_kind = None
            r.note = None
            return
        if d.price is not None and d.currency == "USD":
            years = int((self.cfg.get("min_years") or {}).get(r.tld, 1))
            r.price_year1 = round(d.price * years, 2)
            r.renewal = d.renewal if d.renewal is not None else r.renewal
            r.price_source, r.price_kind = "dynadot_api", "registry"
            r.note = ("Dynadot price, registry premium" if d.premium else "Dynadot price (standard registry)") \
                + (f"; {years}-year minimum, price covers {years} years" if years > 1 else "")

    def godaddy_enrich(self, r: DomainResult) -> None:
        """Official GoDaddy price when a GODADDY_PAT token is set: registry
        premium on a free domain, "buy now" price (PREMIUM inventory) on a
        domain listed on the GoDaddy/Afternic aftermarket. An official price
        replaces a floor or a price read from a page."""
        a = godaddy.check(self.net, r.domain)
        if a is None:
            return
        if a.error:
            r.note = (f"{r.note}; " if r.note else "") + f"GoDaddy: {a.error}"
            return
        if a.price_year1 is None:
            # Seen on 2026-11-30: for a domain on the GoDaddy/Afternic aftermarket the
            # API answers available=false, inventory=PREMIUM and no price. That is at
            # least an official confirmation that the domain is for sale.
            if a.inventory == "PREMIUM" and r.available == 0:
                r.for_sale = 1
                r.sale_venue = r.sale_venue or "godaddy-afternic"
                tag = "GoDaddy: PREMIUM inventory (sale confirmed, price not exposed by the API)"
                r.note = f"{r.note}; {tag}" if r.note else tag
            return
        if a.inventory == "PREMIUM":
            if r.available == 0:
                r.for_sale = 1
                r.sale_venue = r.sale_venue or "godaddy-afternic"
            if a.fees <= 0:
                # PREMIUM with no purchase fee: not a resale price, keep what the page said
                tag = "GoDaddy: PREMIUM inventory, no purchase price exposed"
                r.note = f"{r.note}; {tag}" if r.note else tag
                return
            r.price_year1, r.price_source, r.price_kind = a.price_year1, "godaddy_api", "buy_now"
            r.renewal = a.renewal if a.renewal is not None else r.renewal
            r.note = (f"official GoDaddy price: buy now ${a.fees:,.0f} + registration "
                      f"${a.price_year1 - a.fees:,.2f}")
        elif r.available == 1 and a.available:
            r.price_year1, r.price_source, r.price_kind = a.price_year1, "godaddy_api", "registry"
            r.renewal = a.renewal if a.renewal is not None else r.renewal
            r.note = ("official GoDaddy price, registry premium" if a.inventory == "REGISTRY_PREMIUM"
                      else "official GoDaddy price (registry)")


_JSONLD_PRICE = re.compile(r'"price"\s*:\s*"?(\d+(?:\.\d+)?)"?\s*,\s*"priceCurrency"\s*:\s*"(\w+)"', re.I)
_JSONLD_PRICE_REV = re.compile(r'"priceCurrency"\s*:\s*"(\w+)"\s*,\s*"price"\s*:\s*"?(\d+(?:\.\d+)?)"?', re.I)
_BUY_NOW = re.compile(r"buy\s+(?:it\s+)?now[^$<]{0,40}\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?", re.I)


def extract_price(html: str) -> float | None:
    """Sale price in USD read from the page: schema.org structured data first,
    then a "Buy now … $X" mention. None if nothing reliable."""
    for m in _JSONLD_PRICE.finditer(html):
        if m.group(2).upper() == "USD":
            return float(m.group(1))
    for m in _JSONLD_PRICE_REV.finditer(html):
        if m.group(1).upper() == "USD":
            return float(m.group(2))
    if m := _BUY_NOW.search(html):
        return float(m.group(1).replace(",", ""))
    return None


def dump(results: list[DomainResult]) -> str:
    return json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2)
