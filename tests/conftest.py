import json
from pathlib import Path

import pytest

from wordmark_domains import config
from wordmark_domains.net import Response

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class _Limiter:
    def set_interval(self, host, seconds):
        pass

    def wait(self, host):
        pass


class FakeNet:
    """Stands in for Net: HTTP and DNS routes declared by the test, no network."""

    def __init__(self):
        self.routes = {}          # (method, url) -> Response | callable(json_body) -> Response
        self.ns = {}              # domain -> list | None
        self.limiter = _Limiter()
        self.calls = 0
        self.cache_hits = 0
        self.log = []

    def add(self, url, resp, method="GET"):
        self.routes[(method, url)] = resp

    def request(self, url, *, method="GET", json_body=None, **_):
        self.calls += 1
        self.log.append((method, url, json_body))
        handler = self.routes.get((method, url))
        if handler is None:
            return Response(status=None, url=url, error="route not declared by the test")
        return handler(json_body) if callable(handler) else handler

    def nameservers(self, domain):
        return self.ns.get(domain, [])


def ok(obj, url="https://x") -> Response:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return Response(status=200, url=url, text=text)


@pytest.fixture(autouse=True)
def isolated_api_keys():
    """API keys set during a test (setup.set_secret writes os.environ) never leak into the next one."""
    import os
    names = ("DYNADOT_API_KEY", "GODADDY_PAT", "TLDSPY_API_KEY")
    saved = {n: os.environ.get(n) for n in names}
    for n in names:
        os.environ.pop(n, None)
    yield
    for n, v in saved.items():
        if v is None:
            os.environ.pop(n, None)
        else:
            os.environ[n] = v


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never use the real user folder (preferences, keys) in tests."""
    home = tmp_path / "wordmark-home"
    monkeypatch.setenv("WORDMARK_DOMAINS_HOME", str(home))
    return home


@pytest.fixture
def cfg():
    return config.load()


@pytest.fixture
def net():
    n = FakeNet()
    n.add("https://data.iana.org/rdap/dns.json", ok({"services": [
        [["com"], ["https://rdap.verisign.com/com/v1/"]],
        [["ai"], ["https://rdap.identitydigital.services/rdap/"]],
    ]}))
    n.add("https://api.porkbun.com/api/json/v3/pricing/get", ok({"status": "SUCCESS", "pricing": {
        "com": {"registration": "11.81", "renewal": "11.81"},
        "ai": {"registration": "82.70", "renewal": "82.70"},
    }}), method="POST")
    return n
