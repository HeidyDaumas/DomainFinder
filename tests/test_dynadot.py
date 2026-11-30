from wordmark_domains import dynadot


def test_parse_available_with_price_and_premium_flag():
    data = {"SearchResponse": {"ResponseCode": "0", "SearchHeader": {}, "SearchResults": [
        {"DomainName": "quench.ai", "Available": "yes", "Price": "77.00 in USD", "Status": "success"}]}}
    r = dynadot.parse("quench.ai", data)
    assert (r.available, r.price, r.currency, r.premium) == (True, 77.0, "USD", True)
    data["SearchResponse"]["SearchResults"][0]["Price"] = "44.00 in USD and domain is not premium"
    r = dynadot.parse("quench.ai", data)
    assert (r.price, r.premium) == (44.0, False)


def test_parse_taken_and_errors():
    taken = {"SearchResponse": {"ResponseCode": "0", "SearchResults": [{"DomainName": "x.com", "Available": "no", "Status": "success"}]}}
    r = dynadot.parse("x.com", taken)
    assert r.available is False and r.price is None and r.error is None
    err = {"SearchResponse": {"ResponseCode": "-1", "Status": "error", "Error": "invalid key"}}
    assert "invalid key" in dynadot.parse("x.com", err).error


def test_search_without_key_makes_no_call(net, monkeypatch):
    monkeypatch.delenv(dynadot.ENV_KEY, raising=False)
    assert dynadot.search(net, "x.com") is None and net.calls == 0


def test_parse_real_registration_and_renewal_format():
    data = {"SearchResponse": {"ResponseCode": "0", "SearchResults": [{"DomainName": "zq.ai", "Status": "success",
            "Available": "yes", "Price": "Registration Price: 85.60 in USD and Renewal price: 85.60 in USD and Domain is not a Premium Domain"}]}}
    r = dynadot.parse("zq.ai", data)
    assert (r.available, r.price, r.renewal, r.currency, r.premium) == (True, 85.6, 85.6, "USD", False)


def test_free_domain_gets_dynadot_price_and_conflict_is_flagged(net, cfg, monkeypatch):
    from wordmark_domains.domains import Domains
    from wordmark_domains.net import Response
    from conftest import ok
    monkeypatch.setenv(dynadot.ENV_KEY, "k")
    net.ns["zq.ai"] = []
    net.add("https://rdap.identitydigital.services/rdap/domain/zq.ai", Response(status=404, url="x"))
    url = dynadot.API + "?key=k&command=search&domain0=zq.ai&show_price=1&currency=USD"
    net.add(url, ok({"SearchResponse": {"ResponseCode": "0", "SearchResults": [{"DomainName": "zq.ai", "Status": "success",
            "Available": "yes", "Price": "Registration Price: 85.60 in USD and Renewal price: 85.60 in USD and Domain is not a Premium Domain"}]}}))
    r = Domains(net, cfg).check("zq.ai")
    assert r.available == 1 and r.price_year1 == 171.2 and r.renewal == 85.6 and r.price_source == "dynadot_api"
    net.add(url, ok({"SearchResponse": {"ResponseCode": "0", "SearchResults": [{"DomainName": "zq.ai", "Status": "success", "Available": "no"}]}}))
    r = Domains(net, cfg).check("zq.ai")
    assert r.available is None and "Dynadot says taken" in r.error
