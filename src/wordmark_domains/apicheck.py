"""`wordmark-domains apis`: which price sources are active, and why a key
does not work. Each test costs one request at most."""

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
        out.append(Check("Sale pages (curl_cffi)", "OK",
                         "Afternic/GoDaddy, Atom, Spaceship, asdf.ai read with a browser fingerprint"))
    except ImportError:
        out.append(Check("Sale pages (curl_cffi)", "KO",
                         "curl_cffi missing: resale prices not read (uv tool install --editable . --force)"))

    resp = net.request("https://api.porkbun.com/api/json/v3/pricing/get", method="POST", json_body={},
                       ttl=86400, cache_statuses=(200,))
    out.append(Check("Porkbun price list (no key)", "OK" if resp.status == 200 else "KO",
                     "registry price per TLD" if resp.status == 200 else (resp.error or f"HTTP {resp.status}")))

    if not godaddy.token():
        out.append(Check("GoDaddy v3 (GODADDY_PAT)", "ABSENT",
                         "Personal Access Token: https://developer.godaddy.com/en/personal-access-token"))
    else:
        a = godaddy.check(net, _probe_domain())
        if a is None or a.error:
            # godaddy.check reports a refused token as "... (HTTP 401) ..." or "... (HTTP 403) ..."
            refused = a is not None and any(f"HTTP {code}" in (a.error or "") for code in (401, 403))
            out.append(Check("GoDaddy v3 (GODADDY_PAT)", "KO", (a.error if a else "no response")
                             + (" — regenerate the token on developer.godaddy.com" if refused else "")))
        else:
            out.append(Check("GoDaddy v3 (GODADDY_PAT)", "OK",
                             f"available={a.available} inventory={a.inventory} price={a.price_year1} {a.currency or ''} "
                             "— confirms free/taken/PREMIUM, no resale price"))

    if not dynadot.key():
        out.append(Check("Dynadot v3 (DYNADOT_API_KEY)", "ABSENT",
                         "Dynadot account → Tools → API: unlock API access, allow your IP, copy the Production Key"))
    else:
        d = dynadot.search(net, _probe_domain())
        if d is None or d.error:
            err = d.error if d else "no response"
            hint = (' — "invalid key" means the account is not unlocked for the API, the IP is not allowed '
                    "(Tools → API → IP address), or the change is still propagating (10 min)") if "invalid key" in (err or "") else ""
            out.append(Check("Dynadot v3 (DYNADOT_API_KEY)", "KO", err + hint))
        else:
            out.append(Check("Dynadot v3 (DYNADOT_API_KEY)", "OK",
                             f"available={d.available} price={d.price} {d.currency or ''} renewal={d.renewal} "
                             "— exact registry and premium price; no resale price"))

    if os.environ.get("TLDSPY_API_KEY"):
        out.append(Check("TLDSpy (TLDSPY_API_KEY)", "ABSENT", "key set, but the integration is not written yet (multi-registrar price list)"))
    return out


def public_ip(net: Net) -> str | None:
    resp = net.request("https://api.ipify.org", cache=False)
    return resp.text.strip() if resp.status == 200 else None
