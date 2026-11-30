from conftest import fixture_text, ok

from wordmark_domains.domains import Domains, extract_price
from wordmark_domains.net import Response

RDAP_COM = "https://rdap.verisign.com/com/v1/domain/"
RDAP_AI = "https://rdap.identitydigital.services/rdap/domain/"


def test_free_domain_gets_registry_price_with_ai_two_year_minimum(net, cfg):
    net.add(RDAP_AI + "zxqvbtkl.ai", Response(status=404, url=""))
    r = Domains(net, cfg).check("zxqvbtkl.ai")
    assert r.available == 1 and r.method == "rdap"
    assert r.price_year1 == 165.4            # 82.70 × 2 ans minimum
    assert r.price_source == "grid"


def test_rdap_failure_stays_unknown(net, cfg):
    net.add(RDAP_COM + "anvil.com", Response(status=None, url="", error="timeout"))
    r = Domains(net, cfg).check("anvil.com")
    assert r.available is None and r.method == "error"


def test_nameservers_mean_taken_without_rdap_call(net, cfg):
    net.ns["anvil.com"] = ["ns1.example.net"]
    net.add("http://anvil.com", ok("<html>Our anvils</html>", "https://anvil.com/"))
    r = Domains(net, cfg).check("anvil.com")
    assert r.available == 0 and r.method == "dns"
    assert not any("rdap" in url for _, url, _ in net.log)
    assert r.for_sale == 0                   # site actif, aucun indice


def test_afternic_parking_is_detected_without_price(net, cfg):
    # Cas réel (gleam.ai, 2026-11-30) : NS afternic, page = redirection JS vers /lander,
    # /lander redirige vers forsale.godaddy.com qui répond 403 sans navigateur.
    net.ns["gleam.ai"] = ["ns3.afternic.com", "ns4.afternic.com"]
    net.add("http://gleam.ai", ok(fixture_text("page_afternic_stub.html"), "http://gleam.ai/"))
    net.add("http://gleam.ai/lander", Response(status=403, url="https://forsale.godaddy.com/forsale/gleam.ai?utm=x"))
    r = Domains(net, cfg).check("gleam.ai")
    assert r.for_sale == 1
    assert r.sale_venue == "godaddy-afternic"
    assert r.sale_url.startswith("https://forsale.godaddy.com/")
    assert r.price_year1 is None


def test_spaceship_lander_price_is_read_from_structured_data(net, cfg):
    net.ns["lunar.ai"] = ["launch1.spaceship.net", "launch2.spaceship.net"]
    net.add("http://lunar.ai", ok(fixture_text("page_spaceship_forsale.html"), "http://lunar.ai/"))
    r = Domains(net, cfg).check("lunar.ai")
    assert r.for_sale == 1
    assert r.price_year1 == 1111111.0
    assert r.price_source == "listing_page"


def test_unreachable_page_leaves_sale_untested(net, cfg):
    net.ns["moor.com"] = ["ns1.mailbank.com"]
    net.add("http://moor.com", Response(status=None, url="http://moor.com", error="timeout"))
    r = Domains(net, cfg).check("moor.com")
    assert r.available == 0 and r.for_sale is None


def test_extract_price_variants():
    assert extract_price('"priceCurrency": "USD", "price": "2500"') == 2500.0
    assert extract_price('"price": "900", "priceCurrency": "EUR"') is None    # USD seulement
    assert extract_price("Buy now for $3,995") == 3995.0
    assert extract_price("<html>nothing</html>") is None
