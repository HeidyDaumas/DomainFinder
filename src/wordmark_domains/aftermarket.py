"""Prix du marché secondaire : pages de vente derrière Akamai ou Cloudflare.

Afternic/GoDaddy (forsale.godaddy.com) et Atom refusent les clients HTTP
ordinaires (403, même Chrome headless) mais acceptent une empreinte TLS de
navigateur : on passe par `curl_cffi` quand il est installé. Sans lui, le prix
reste inconnu — jamais deviné.

Afternic : le HTML embarque le JSON du lander. Si `domainData.buyNowEnabled`,
`buyNowPrice` est le prix « acheter maintenant » ; sinon `minPrice` est le
prix affiché (gabarit « demande de prix » : prix minimal que le vendeur
accepte de montrer). `landerSettings.goValue.price` est l'estimation GoDaddy
(GoValue) en micro-dollars : un repère, pas un prix de vente.
Atom et Spaceship publient le prix en JSON-LD, lu par `domains.extract_price`.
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
MIN_INTERVAL_BY_HOST = {ATOM_HOST: 3.0}      # Atom répond 429 au-delà d'environ une requête toutes les 3 s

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
    """URL canonique de la page de vente d'après la place de marché repérée."""
    if venue == "godaddy-afternic":
        return f"https://{AFTERNIC_HOST}/forsale/{domain}?locale=en-US"
    if venue == "atom":
        return f"https://{ATOM_HOST}/name/{domain}"
    return fallback


def fetch(net: Net, url: str, *, ttl: float | None = None) -> Response:
    """Page de vente relue avec une empreinte de navigateur (Net.request_browser).
    Un réseau sans cette capacité (tests) renvoie une erreur, jamais un 200."""
    browser = getattr(net, "request_browser", None)
    if browser is None:
        return Response(status=None, url=url, error="relecture navigateur indisponible")
    host = url.split("/")[2] if "//" in url else ""
    return browser(url, ttl=ttl, min_interval=MIN_INTERVAL_BY_HOST.get(host, MIN_INTERVAL_S))


@dataclass
class Quote:
    price: float | None            # USD
    kind: str | None               # buy_now | min_price
    currency: str = "USD"
    appraisal: float | None = None  # GoValue, USD — repère seulement
    template: str | None = None
    note: str | None = None


def _balanced_object(text: str, start: int) -> str | None:
    """Objet JSON commençant à l'accolade `start`, accolades imbriquées et
    chaînes échappées comprises. None si l'objet n'est pas fermé."""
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
    """Prix lu dans le JSON embarqué d'un lander Afternic/GoDaddy. None si la
    page n'est pas un lander Afternic."""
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
        price, kind, label = buy_now, "buy_now", "prix « acheter maintenant » Afternic"
    elif min_price > 0:
        price, kind, label = min_price, "min_price", "prix affiché Afternic (minPrice, demande de prix)"
    else:
        price, kind, label = None, None, "lander Afternic sans prix public (offre libre)"
    note = label
    if appraisal is not None:
        note += f" ; estimation GoValue {appraisal:,.0f} $".replace(",", " ")
    if currency != "USD":
        note += f" ; devise affichée {currency}"
    return Quote(price=price, kind=kind, currency=currency, appraisal=appraisal,
                 template=template, note=note)


def extract_secondary(html: str) -> tuple[float | None, str | None]:
    """Prix lu sur une page de vente qui n'a ni JSON-LD ni « Buy now … $X » en
    texte continu (cf. domains.extract_price). Renvoie (prix USD, nature) :
    - « Buy now » suivi du prix dans des balises séparées (asdf.ai) → listing ;
    - Spaceship en mode « make an offer » : `minOfferPrice` → floor, offre
      minimale du vendeur, pas un prix d'achat ;
    - balise Open Graph `og:price:amount` → listing (dernier recours : parfois
      périmée par rapport au prix affiché).
    """
    text = _TAGS.sub(" ", html)
    if m := _BUY_NOW_TEXT.search(text):
        return float(m.group(1).replace(",", "")), "listing"
    if m := _SPACESHIP_MIN_OFFER.search(html):
        return float(m.group(1)), "floor"
    if m := _OG_PRICE.search(html):
        return float(m.group(1) or m.group(2)), "listing"
    return None, None
