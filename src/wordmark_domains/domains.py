"""Domaines : disponibilité (DNS + RDAP), indice de vente, prix.

Règle d'or : un statut qu'on ne connaît pas reste inconnu (None). Une erreur
réseau n'est jamais un « libre », un « pas d'indice de vente » n'est jamais un
« invendable ».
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
    available: int | None = None        # 1 libre | 0 pris | None inconnu
    method: str = "error"               # dns | rdap | error
    nameservers: list[str] = field(default_factory=list)
    raw_status: str | None = None
    for_sale: int | None = None         # 1 indice | 0 aucun indice | None non testé
    sale_venue: str | None = None
    sale_url: str | None = None
    price_year1: float | None = None    # USD ; registre (durée min. comprise) ou prix de vente
    renewal: float | None = None
    price_source: str | None = None     # grid | listing_page | afternic_lander
    price_kind: str | None = None       # registry | buy_now | listing | floor (offre minimale : pas un prix d'achat)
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
            return None, None, f"pas de serveur RDAP connu pour .{tld}"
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

    # ------------------------------------------------------------ prix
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

    # ------------------------------------------------------- marché secondaire
    def detect_sale(self, r: DomainResult) -> None:
        am = self.cfg.get("aftermarket") or {}
        for suffix, venue in (am.get("ns_patterns") or {}).items():
            if any(ns == suffix or ns.endswith("." + suffix) for ns in r.nameservers):
                r.for_sale, r.sale_venue = 1, venue
                break

        page = self.net.request(f"http://{r.domain}", cache_statuses=(200, 403, 404))
        # Afternic/GoDaddy : la page d'accueil n'est qu'une redirection JS vers /lander
        if page.status == 200 and re.search(r"location\.href\s*=\s*[\"']/lander", page.text):
            page = self.net.request(f"http://{r.domain}/lander", cache_statuses=(200, 403, 404))
        if page.status is None:
            if r.for_sale is None:
                r.note = f"page d'accueil injoignable ({page.error})"
            return

        host = (urlsplit(page.url).hostname or "").lower()
        for sale_host, venue in (am.get("sale_hosts") or {}).items():
            if host == sale_host or host.endswith("." + sale_host):
                r.for_sale, r.sale_venue, r.sale_url = 1, r.sale_venue or venue, page.url
                break

        text = page.text.lower()
        if page.status == 200 and any(m in text for m in am.get("page_markers") or []):
            if r.for_sale != 1:
                r.note = "indice de vente textuel seulement : à confirmer sur la page"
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
                r.note = "en vente, prix non affiché ou illisible sans navigateur"

        elif r.for_sale is None:
            r.for_sale = 0

    def aftermarket_price(self, r: DomainResult, page_url: str) -> tuple[float | None, str | None, str | None]:
        """Page de vente relue avec une empreinte de navigateur (aftermarket.py) :
        lander Afternic (JSON embarqué) ou JSON-LD (Atom, Spaceship).
        Renvoie (prix, source, nature). Nature `floor` = offre minimale du vendeur
        (lander « demande de prix ») : un plancher, jamais un prix d'achat."""
        if (self.cfg.get("aftermarket") or {}).get("browser_fetch", True) is False:
            # refus enregistré à l'onboarding : pas de lecture avec empreinte de navigateur
            if r.note is None:
                r.note = "prix non relu : lecture des pages de vente désactivée (wordmark-domains setup)"
            return None, None, None
        url = aftermarket.sale_page_url(r.domain, r.sale_venue, r.sale_url or page_url)
        if not url:
            return None, None, None
        resp = aftermarket.fetch(self.net, url)
        if resp.status != 200:
            if resp.status is not None and r.note is None:
                r.note = f"page de vente non relue (HTTP {resp.status})"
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

    # ------------------------------------------------------------- entrée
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
                r.error = (r.error or "") + " ; DNS sans réponse"

        if r.available == 1:
            r.price_year1, r.renewal = self.registry_price(tld)
            r.price_source = "grid" if r.price_year1 is not None else None
            r.price_kind = "registry" if r.price_year1 is not None else None
            r.note = "prix registre standard ; un tarif premium reste possible (non vérifié)"
        elif r.available == 0 and sale and tld in set(self.cfg.get("priority") or []):
            self.detect_sale(r)
        if tld in set(self.cfg.get("priority") or []):
            self.dynadot_enrich(r)
            self.godaddy_enrich(r)
        return r

    def dynadot_enrich(self, r: DomainResult) -> None:
        """Dynadot (clé DYNADOT_API_KEY) : sur un domaine libre, prix exact
        d'enregistrement et de renouvellement, premium compris — plus précis
        que la grille Porkbun. Sur un domaine pris, Dynadot ne dit que « no »
        (aucun prix de marché secondaire : vérifié le 2026-11-30)."""
        if r.available != 1:
            return
        d = dynadot.search(self.net, r.domain)
        if d is None or d.error or d.available is None:
            return
        if d.available is False:
            r.available, r.method = None, "error"
            r.error = "RDAP dit libre, Dynadot dit pris : statut incertain, à confirmer chez un registrar"
            r.price_year1 = r.renewal = r.price_source = r.price_kind = None
            r.note = None
            return
        if d.price is not None and d.currency == "USD":
            years = int((self.cfg.get("min_years") or {}).get(r.tld, 1))
            r.price_year1 = round(d.price * years, 2)
            r.renewal = d.renewal if d.renewal is not None else r.renewal
            r.price_source, r.price_kind = "dynadot_api", "registry"
            r.note = ("prix Dynadot, premium du registre" if d.premium else "prix Dynadot (registre standard)") \
                + (f" ; {years} ans minimum" if years > 1 else "")

    def godaddy_enrich(self, r: DomainResult) -> None:
        """Prix officiel GoDaddy quand un jeton GODADDY_PAT est présent : premium
        registre sur un domaine libre, prix « acheter maintenant » (inventaire
        PREMIUM) sur un domaine du marché secondaire GoDaddy/Afternic. Un prix
        officiel remplace un plancher ou un prix lu sur une page."""
        a = godaddy.check(self.net, r.domain)
        if a is None:
            return
        if a.error:
            r.note = (f"{r.note} ; " if r.note else "") + f"GoDaddy : {a.error}"
            return
        if a.price_year1 is None:
            # Constaté le 2026-11-30 : pour un domaine du marché secondaire GoDaddy/Afternic
            # l'API répond available=false, inventory=PREMIUM et aucun prix. C'est au
            # moins une confirmation officielle de la mise en vente.
            if a.inventory == "PREMIUM" and r.available == 0:
                r.for_sale = 1
                r.sale_venue = r.sale_venue or "godaddy-afternic"
                tag = "GoDaddy : inventaire PREMIUM (vente confirmée, prix non exposé par l'API)"
                r.note = f"{r.note} ; {tag}" if r.note else tag
            return
        if a.inventory == "PREMIUM":
            if r.available == 0:
                r.for_sale = 1
                r.sale_venue = r.sale_venue or "godaddy-afternic"
            if a.fees <= 0:
                # PREMIUM sans frais d'achat : pas un prix de revente, on garde ce que la page a dit
                tag = "GoDaddy : inventaire PREMIUM sans prix d'achat exposé"
                r.note = f"{r.note} ; {tag}" if r.note else tag
                return
            r.price_year1, r.price_source, r.price_kind = a.price_year1, "godaddy_api", "buy_now"
            r.renewal = a.renewal if a.renewal is not None else r.renewal
            r.note = (f"prix officiel GoDaddy : achat immédiat {a.fees:,.0f} $ + enregistrement "
                      f"{a.price_year1 - a.fees:,.2f} $").replace(",", " ")
        elif r.available == 1 and a.available:
            r.price_year1, r.price_source, r.price_kind = a.price_year1, "godaddy_api", "registry"
            r.renewal = a.renewal if a.renewal is not None else r.renewal
            r.note = ("prix officiel GoDaddy, premium du registre" if a.inventory == "REGISTRY_PREMIUM"
                      else "prix officiel GoDaddy (registre)")


_JSONLD_PRICE = re.compile(r'"price"\s*:\s*"?(\d+(?:\.\d+)?)"?\s*,\s*"priceCurrency"\s*:\s*"(\w+)"', re.I)
_JSONLD_PRICE_REV = re.compile(r'"priceCurrency"\s*:\s*"(\w+)"\s*,\s*"price"\s*:\s*"?(\d+(?:\.\d+)?)"?', re.I)
_BUY_NOW = re.compile(r"buy\s+(?:it\s+)?now[^$<]{0,40}\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?", re.I)


def extract_price(html: str) -> float | None:
    """Prix de vente en USD lu dans la page : données structurées schema.org
    d'abord, mention « Buy now … $X » ensuite. None si rien de fiable."""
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
