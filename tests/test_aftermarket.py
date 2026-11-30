from conftest import fixture_text, ok

from wordmark_domains import aftermarket
from wordmark_domains.domains import Domains
from wordmark_domains.net import Response


def test_parse_afternic_min_price_and_appraisal():
    q = aftermarket.parse_afternic(fixture_text("page_afternic_lander.html"))
    assert q is not None and q.price == 295000.0 and q.kind == "min_price" and q.currency == "USD"
    assert q.appraisal == 275134.0 and q.template == "AN_PRICE_REQUEST"
    assert "minPrice" in q.note and "GoValue" in q.note


def test_parse_afternic_buy_now_wins_and_non_lander_is_none():
    html = ('{"domainData":{"name":"x.com","minPrice":500,"minPriceDisplay":"$500.00",'
            '"buyNowEnabled":true,"buyNowPrice":2500,"buyNowPriceDisplay":"$2,500.00"}}')
    q = aftermarket.parse_afternic(html)
    assert q.price == 2500.0 and q.kind == "buy_now"
    assert aftermarket.parse_afternic("<html>nothing here</html>") is None
    q = aftermarket.parse_afternic('{"domainData":{"name":"y.com","minPrice":0,"buyNowEnabled":false,"buyNowPrice":0}}')
    assert q is not None and q.price is None and q.kind is None


def test_sale_page_url_by_venue():
    assert aftermarket.sale_page_url("plenum.com", "godaddy-afternic", None) == \
        "https://forsale.godaddy.com/forsale/plenum.com?locale=en-US"
    assert aftermarket.sale_page_url("x.ai", "atom", None) == "https://www.atom.com/name/x.ai"
    assert aftermarket.sale_page_url("x.ai", None, "http://x.ai/") == "http://x.ai/"


def test_detect_sale_reads_afternic_price_through_aftermarket(net, cfg, monkeypatch):
    net.ns["plenum.com"] = ["ns1.afternic.com", "ns2.afternic.com"]
    net.add("http://plenum.com", Response(status=403, url="https://forsale.godaddy.com/forsale/plenum.com"))
    monkeypatch.setattr(aftermarket, "fetch", lambda n, url, ttl=None: ok(
        fixture_text("page_afternic_lander.html"), url="https://forsale.godaddy.com/forsale/plenum.com"))
    r = Domains(net, cfg).check("plenum.com")
    assert r.available == 0 and r.for_sale == 1 and r.sale_venue == "godaddy-afternic"
    assert r.price_year1 == 295000.0 and r.price_source == "afternic_lander" and r.price_kind == "floor"
    assert r.renewal == 11.81 and "GoValue" in r.note


def test_detect_sale_without_curl_cffi_keeps_price_unknown(net, cfg, monkeypatch):
    net.ns["plenum.com"] = ["ns1.afternic.com"]
    net.add("http://plenum.com", Response(status=403, url="https://forsale.godaddy.com/forsale/plenum.com"))
    monkeypatch.setattr(aftermarket, "fetch", lambda n, url, ttl=None: Response(status=None, url=url, error="curl_cffi not installed"))
    r = Domains(net, cfg).check("plenum.com")
    assert r.for_sale == 1 and r.price_year1 is None and "without a browser" in r.note


def test_parse_afternic_handles_nested_objects_and_escaped_strings():
    html = ('{"domainData":{"name":"brisk.com","displayName":"br\\"isk.com","leaseToOwn":{"months":12,"monthly":{"amount":187500}},'
            '"minPrice":750000,"minPriceDisplay":"$750,000.00","buyNowEnabled":true,"buyNowPrice":2250000,'
            '"buyNowPriceDisplay":"$2,250,000.00"},"landerSettings":{"landerTemplate":"AN_PRICE_REQUEST","goValue":{"price":1000000}}}')
    q = aftermarket.parse_afternic(html)
    assert q.price == 2250000.0 and q.kind == "buy_now" and q.appraisal == 1.0


def test_floor_price_is_never_acquirable(cfg):
    from wordmark_domains.decide import decide
    from wordmark_domains.domains import DomainResult
    from wordmark_domains.models import TmResult
    from wordmark_domains.words import Word
    tm = TmResult(word="x")
    cfg["domains"]["max_price_usd"]["com"] = 20000
    floor = DomainResult(domain="x.com", tld="com", available=0, method="dns", for_sale=1,
                         sale_venue="godaddy-afternic", price_year1=5000.0, price_kind="floor")
    buy = DomainResult(domain="x.com", tld="com", available=0, method="dns", for_sale=1,
                       sale_venue="godaddy-afternic", price_year1=5000.0, price_kind="buy_now")
    ai = DomainResult(domain="x.ai", tld="ai", available=0, method="dns", for_sale=0)
    v = decide(Word(word="x", pos="noun"), tm, {"com": floor, "ai": ai}, cfg)
    assert v.decision == "GO_COND" and "floor $5,000" in v.reason and not v.domains["com"].acquirable
    assert v.priority_cost is None and v.priority_domains == 4
    v2 = decide(Word(word="x", pos="noun"), tm, {"com": buy, "ai": ai}, cfg)
    assert v2.decision == "GO" and v2.priority_cost == 5000.0


def test_extract_secondary_spaceship_floor_asdf_buy_now_and_og_fallback():
    spaceship = ("<script>window.cfg = { offerEnabled: true, buyItNowOnlyEnabled: false, "
                 "minOfferPrice: parseFloat('99500'), formattedMinOfferPrice: '$99,500', }</script>")
    assert aftermarket.extract_secondary(spaceship) == (99500.0, "floor")
    asdf = ('<meta content="750000" property="og:price:amount"><h5 id="buyNowHeading">Buy now</h5>'
            '<div class="price"><h5>USD $360,000</h5></div>')
    assert aftermarket.extract_secondary(asdf) == (360000.0, "listing")
    og_only = '<meta property="og:price:amount" content="4200"><p>Make an offer</p>'
    assert aftermarket.extract_secondary(og_only) == (4200.0, "listing")
    assert aftermarket.extract_secondary("<p>This domain may be for sale.</p>") == (None, None)


def test_spaceship_make_offer_page_gives_floor_not_purchase(net, cfg):
    net.ns["tally.ai"] = ["launch1.spaceship.net", "launch2.spaceship.net"]
    net.add("http://tally.ai", ok("<html><title>tally.ai for sale | Spaceship.com</title><p>Can I make an offer?</p>"
                                  "<script>minOfferPrice: parseFloat('99500'), formattedMinOfferPrice: '$99,500',</script></html>",
                                  url="http://tally.ai"))
    r = Domains(net, cfg).check("tally.ai")
    assert r.for_sale == 1 and r.sale_venue == "spaceship"
    assert r.price_year1 == 99500.0 and r.price_kind == "floor"
