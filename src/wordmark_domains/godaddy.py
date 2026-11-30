"""Prix officiels GoDaddy — API Domains v3, `GET /v3/domains/check-availability`.

Trois inventaires dans la réponse : `REGISTRY` (prix registre), `REGISTRY_PREMIUM`
(premium du registre) et `PREMIUM` (marché secondaire GoDaddy/Afternic : prix
« acheter maintenant » plus frais `ONE_TIME_PREMIUM_DOMAIN_PURCHASE`). C'est la
seule source officielle du prix d'un domaine en vente chez Afternic ; elle
remplace le plancher lu sur le lander quand elle répond.

Nécessite un Personal Access Token (developer.godaddy.com → « API Tokens »),
lu dans la variable d'environnement GODADDY_PAT. Sans jeton : aucun appel.
Les montants sont en unités mineures (USD : cents) : « value 919 » = 9,19 $.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlencode

from .net import Net

API = "https://api.godaddy.com/v3/domains/check-availability"
ENV_TOKEN = "GODADDY_PAT"
MINOR_UNITS = {"JPY": 1, "KRW": 1}      # ISO 4217 : 0 décimale ; tout le reste 2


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
    price_year1: float | None      # prix période 1 + frais premium, en devise `currency`
    renewal: float | None
    fees: float
    currency: str | None
    error: str | None = None

    @property
    def kind(self) -> str | None:
        """Nature du prix au sens de DomainResult.price_kind."""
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
    # Forme réelle (2026-11-30) : {"fee": {"currencyCode": "USD", "value": 499900},
    # "type": "ONE_TIME_PREMIUM_DOMAIN_PURCHASE"} — le prix « acheter maintenant »
    # d'un listing Afternic achetable chez GoDaddy est ce frais, pas `price`
    # (qui n'est que l'enregistrement de l'année 1, ~23 $).
    for fee in (first.get("fees") or []) if first else []:
        amount, _ = money(fee.get("fee") or fee.get("price") or fee.get("amount") or fee)
        fees += amount or 0.0
    total = None if price is None else round(price + fees, 2)
    return Availability(domain=data.get("domain") or domain, available=data.get("available"),
                        definitive=data.get("definitive"), inventory=data.get("inventory"),
                        price_year1=total, renewal=renewal if renewal is not None else price,
                        fees=round(fees, 2), currency=cur)


def check(net: Net, domain: str, *, pat: str | None = None, optimize: str = "ACCURACY") -> Availability | None:
    """None si aucun jeton. Réponse mise en cache par Net (l'en-tête
    d'autorisation n'entre pas dans la clé ni dans le fichier de cache)."""
    pat = pat or token()
    if not pat:
        return None
    net.limiter.set_interval("api.godaddy.com", 1.5)          # 429 observés à 1 requête / s avec 4 fils
    url = f"{API}?{urlencode({'domain': domain, 'optimizeFor': optimize})}"
    resp = net.request(url, headers={"Authorization": f"Bearer {pat}", "Accept": "application/json"},
                       cache_statuses=(200,))
    if resp.status == 429:
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error="GoDaddy : limite de débit (HTTP 429), réessayer plus tard")
    if resp.status in (401, 403):
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error=f"GoDaddy : jeton refusé (HTTP {resp.status}) — expiré ou révoqué ?")
    if resp.status != 200:
        return Availability(domain, None, None, None, None, None, 0.0, None,
                            error=resp.error or f"GoDaddy HTTP {resp.status}")
    try:
        data = resp.json()
    except ValueError:
        return Availability(domain, None, None, None, None, None, 0.0, None, error="GoDaddy : réponse non JSON")
    return parse(domain, data)
