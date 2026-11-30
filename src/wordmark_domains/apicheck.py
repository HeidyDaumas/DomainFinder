"""`wordmark-domains apis` : quelles sources de prix sont actives, et pourquoi
une clé ne marche pas. Chaque test coûte une requête au plus."""

from __future__ import annotations

import os
import random
import string
from dataclasses import dataclass

from . import dynadot, godaddy
from .net import Net


@dataclass
class Check:
    name: str
    status: str        # OK | ABSENT | KO
    detail: str


def _probe_domain() -> str:
    return "zq" + "".join(random.choices(string.ascii_lowercase + string.digits, k=10)) + ".com"


def run(net: Net) -> list[Check]:
    out: list[Check] = []

    try:
        import curl_cffi  # noqa: F401
        out.append(Check("Pages de vente (curl_cffi)", "OK",
                         "Afternic/GoDaddy, Atom, Spaceship, asdf.ai relus avec une empreinte de navigateur"))
    except ImportError:
        out.append(Check("Pages de vente (curl_cffi)", "KO",
                         "curl_cffi absent : prix de revente non lus (uv tool install --editable . --force)"))

    resp = net.request("https://api.porkbun.com/api/json/v3/pricing/get", method="POST", json_body={},
                       ttl=86400, cache_statuses=(200,))
    out.append(Check("Grille Porkbun (sans clé)", "OK" if resp.status == 200 else "KO",
                     "prix registre par extension" if resp.status == 200 else (resp.error or f"HTTP {resp.status}")))

    if not godaddy.token():
        out.append(Check("GoDaddy v3 (GODADDY_PAT)", "ABSENT",
                         "Personal Access Token : https://developer.godaddy.com/en/personal-access-token"))
    else:
        a = godaddy.check(net, _probe_domain())
        if a is None or a.error:
            out.append(Check("GoDaddy v3 (GODADDY_PAT)", "KO", (a.error if a else "aucune réponse")
                             + (" — régénérer le jeton sur developer.godaddy.com" if a and "jeton" in (a.error or "") else "")))
        else:
            out.append(Check("GoDaddy v3 (GODADDY_PAT)", "OK",
                             f"libre={a.available} inventaire={a.inventory} prix={a.price_year1} {a.currency or ''} "
                             "— confirme libre/pris/PREMIUM, aucun prix de revente"))

    if not dynadot.key():
        out.append(Check("Dynadot v3 (DYNADOT_API_KEY)", "ABSENT",
                         "compte Dynadot → Tools → API : déverrouiller, autoriser votre IP, copier la Production Key"))
    else:
        d = dynadot.search(net, _probe_domain())
        if d is None or d.error:
            err = d.error if d else "aucune réponse"
            hint = (" — « invalid key » = compte non déverrouillé pour l'API, IP non autorisée "
                    "(Tools → API → IP address), ou propagation en cours (10 min)") if "invalid key" in (err or "") else ""
            out.append(Check("Dynadot v3 (DYNADOT_API_KEY)", "KO", err + hint))
        else:
            out.append(Check("Dynadot v3 (DYNADOT_API_KEY)", "OK",
                             f"libre={d.available} prix={d.price} {d.currency or ''} renouvellement={d.renewal} "
                             "— prix registre exact et premium ; aucun prix de revente"))

    if os.environ.get("TLDSPY_API_KEY"):
        out.append(Check("TLDSpy (TLDSPY_API_KEY)", "ABSENT", "clé présente mais intégration non écrite (grille multi-registrars)"))
    return out


def public_ip(net: Net) -> str | None:
    resp = net.request("https://api.ipify.org", cache=False)
    return resp.text.strip() if resp.status == 200 else None
