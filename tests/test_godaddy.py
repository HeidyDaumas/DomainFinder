import pytest

from conftest import ok

from wordmark_domains import godaddy
from wordmark_domains.domains import Domains
from wordmark_domains.net import Response

URL = "https://api.godaddy.com/v3/domains/check-availability?domain=%s&optimizeFor=ACCURACY"


def test_parse_registry_premium_and_aftermarket():
    reg = godaddy.parse("x.com", {"domain": "x.com", "available": True, "definitive": True, "inventory": "REGISTRY",
                                  "prices": [{"term": "YEAR", "period": 1, "price": {"currencyCode": "USD", "value": 919}}]})
    assert (reg.available, reg.price_year1, reg.renewal, reg.kind) == (True, 9.19, 9.19, "registry")
    prem = godaddy.parse("y.com", {"domain": "y.com", "available": True, "inventory": "PREMIUM", "prices": [
        {"term": "YEAR", "period": 1, "price": {"currencyCode": "USD", "value": 499900},
         "renewalPrice": {"currencyCode": "USD", "value": 1999},
         "fees": [{"type": "ONE_TIME_PREMIUM_DOMAIN_PURCHASE", "fee": {"currencyCode": "USD", "value": 9900}}]}]})
    assert prem.price_year1 == 5098.0 and prem.fees == 99.0 and prem.renewal == 19.99 and prem.kind == "buy_now"
    err = godaddy.parse("z.zzz", {"domain": "z.zzz", "error": {"name": "UNSUPPORTED_TLD", "message": "nope"}})
    assert err.price_year1 is None and "UNSUPPORTED_TLD" in err.error


def test_check_without_token_does_nothing(net, monkeypatch):
    monkeypatch.delenv(godaddy.ENV_TOKEN, raising=False)
    assert godaddy.check(net, "x.com") is None and net.calls == 0


def test_official_price_overrides_floor(net, cfg, monkeypatch):
    monkeypatch.setenv(godaddy.ENV_TOKEN, "pat-test")
    net.ns["plenum.com"] = ["ns1.afternic.com", "ns2.afternic.com"]
    net.add("http://plenum.com", Response(status=403, url="https://forsale.godaddy.com/forsale/plenum.com"))
    net.add(URL % "plenum.com", ok({"domain": "plenum.com", "available": True, "inventory": "PREMIUM", "prices": [
        {"term": "YEAR", "period": 1, "price": {"currencyCode": "USD", "value": 2299},
         "fees": [{"type": "ONE_TIME_PREMIUM_DOMAIN_PURCHASE", "fee": {"currencyCode": "USD", "value": 29497701}}]}]}))
    r = Domains(net, cfg).check("plenum.com")
    assert r.available == 0 and r.for_sale == 1 and r.sale_venue == "godaddy-afternic"
    assert r.price_year1 == 295000.0 and r.price_kind == "buy_now" and r.price_source == "godaddy_api"
    assert "achat immédiat" in r.note


def test_registry_premium_price_on_free_domain(net, cfg, monkeypatch):
    monkeypatch.setenv(godaddy.ENV_TOKEN, "pat-test")
    net.ns["quench.ai"] = []
    net.add("https://rdap.identitydigital.services/rdap/domain/quench.ai", Response(status=404, url="x"))
    net.add(URL % "quench.ai", ok({"domain": "quench.ai", "available": True, "inventory": "REGISTRY_PREMIUM", "prices": [
        {"term": "YEAR", "period": 2, "price": {"currencyCode": "USD", "value": 189900}}]}))
    r = Domains(net, cfg).check("quench.ai")
    assert r.available == 1 and r.price_year1 == 1899.0 and r.price_kind == "registry" and "premium" in r.note


def test_premium_without_price_confirms_sale(net, cfg, monkeypatch):
    monkeypatch.setenv(godaddy.ENV_TOKEN, "pat-test")
    net.ns["convoco.com"] = ["ns1.afternic.com"]
    net.add("http://convoco.com", Response(status=403, url="https://forsale.godaddy.com/forsale/convoco.com"))
    net.add(URL % "convoco.com", ok({"available": False, "definitive": True, "domain": "convoco.com", "inventory": "PREMIUM"}))
    r = Domains(net, cfg).check("convoco.com")
    assert r.for_sale == 1 and r.sale_venue == "godaddy-afternic" and r.price_year1 is None
    assert "PREMIUM" in r.note


def test_premium_without_fee_is_not_a_price(net, cfg, monkeypatch):
    monkeypatch.setenv(godaddy.ENV_TOKEN, "pat-test")
    net.ns["lilting.com"] = ["ns1.hugedomains.com"]
    net.add("http://lilting.com", Response(status=200, url="https://www.hugedomains.com/domain_profile.cfm?d=lilting.com", text="<p>This domain is for sale</p>"))
    net.add(URL % "lilting.com", ok({"domain": "lilting.com", "available": True, "inventory": "PREMIUM", "prices": [
        {"term": "YEAR", "period": 1, "price": {"currencyCode": "USD", "value": 2299}}]}))
    r = Domains(net, cfg).check("lilting.com")
    assert r.for_sale == 1 and r.price_year1 is None and "sans prix d'achat" in r.note
