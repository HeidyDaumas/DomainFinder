"""Dynadot — API v3 (`api3.json`, clé seule), commande `search` avec prix.

Dynadot est registrar et place de marché, et partenaire du réseau Afternic :
sa recherche affiche les prix premium et, selon les cas, les prix du marché
secondaire. Le champ `Price` est un texte (« 77.00 in USD », « 44.00 in USD and
domain is not premium ») : on en extrait le montant et la devise, et on garde
le texte brut pour juger. Compte « regular » : 1 domaine par appel, 60 appels
par minute. Clé : compte Dynadot → Tools → API, variable DYNADOT_API_KEY.
Sans clé : aucun appel.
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
# Formats observés le 2026-11-30 : « Registration Price: 11.62 in USD and Renewal
# price: 11.62 in USD and Domain is not a Premium Domain » ; documentation :
# « 77.00 in USD », « 44.00 in USD and domain is not premium ».
_PRICE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:in\s+)?([A-Z]{3})")
_REG = re.compile(r"(?i)registration price:\s*(\d[\d,]*(?:\.\d+)?)\s*in\s*([A-Z]{3})")
_REN = re.compile(r"(?i)renewal price:\s*(\d[\d,]*(?:\.\d+)?)\s*in\s*([A-Z]{3})")


def key() -> str | None:
    return os.environ.get(ENV_KEY) or None


@dataclass
class SearchResult:
    domain: str
    available: bool | None         # None = réponse inexploitable
    price: float | None            # prix d'enregistrement (1 an) dans `currency`
    currency: str | None
    premium: bool | None           # True si le texte ne dit pas « not premium » et qu'un prix est là
    raw_price: str | None
    renewal: float | None = None
    error: str | None = None


def parse(domain: str, data: dict) -> SearchResult:
    body = data.get("SearchResponse") or data
    if str(body.get("ResponseCode", body.get("SuccessCode", "0"))) not in ("0", "success"):
        return SearchResult(domain, None, None, None, None, None,
                            error=str(body.get("Error") or body.get("Status") or "Dynadot : échec"))
    results = body.get("SearchResults") or []
    if not results:
        return SearchResult(domain, None, None, None, None, None, error="Dynadot : aucun résultat")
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
    """None si aucune clé. La clé voyage dans l'URL (format imposé par Dynadot) :
    la réponse n'est donc PAS mise en cache par Net (cache=False), pour ne pas
    écrire la clé sur disque."""
    api_key = api_key or key()
    if not api_key:
        return None
    net.limiter.set_interval(HOST, 1.1)             # compte regular : 1 requête / s
    url = f"{API}?{urlencode({'key': api_key, 'command': 'search', 'domain0': domain, 'show_price': '1', 'currency': currency})}"
    resp = net.request(url, cache=False, headers={"Accept": "application/json"})
    if resp.status != 200:
        return SearchResult(domain, None, None, None, None, None, error=resp.error or f"Dynadot HTTP {resp.status}")
    try:
        data = resp.json()
    except ValueError:
        return SearchResult(domain, None, None, None, None, None, error="Dynadot : réponse non JSON")
    return parse(domain, data)
