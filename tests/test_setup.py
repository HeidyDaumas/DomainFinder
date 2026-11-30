"""Onboarding : dossier utilisateur, préférences, clés, état sans secret."""

import json
import os
import stat

import pytest
from conftest import fixture_text, ok

from wordmark_domains import config
from wordmark_domains import setup as S
from wordmark_domains.domains import Domains


def test_init_creates_private_files_and_never_overwrites(isolated_home):
    info = S.init()
    assert len(info["created"]) == 2
    assert not (S.env_path().stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))
    S.env_path().write_text("GODADDY_PAT=keep\n", encoding="utf-8")
    assert S.init()["created"] == []
    assert "keep" in S.env_path().read_text(encoding="utf-8")


def test_preferences_are_merged_after_defaults(isolated_home):
    S.set_values(["domains.priority=[com]", "domains.budget_total_usd=20000",
                  "domains.aftermarket.browser_fetch=false"])
    cfg = config.load()
    assert cfg["domains"]["priority"] == ["com"]
    assert cfg["domains"]["budget_total_usd"] == 20000
    assert cfg["domains"]["aftermarket"]["browser_fetch"] is False
    assert cfg["domains"]["aftermarket"]["ns_patterns"]          # le reste des défauts est gardé
    assert config.load(None, **{"domains.priority": ["ai"]})["domains"]["priority"] == ["ai"]


def test_secret_names_are_refused_in_preferences(isolated_home):
    with pytest.raises(ValueError):
        S.set_values(["DYNADOT_API_KEY=abc"])


def test_secret_goes_to_env_file_and_status_never_shows_it(isolated_home, monkeypatch):
    monkeypatch.delenv("DYNADOT_API_KEY", raising=False)
    S.init()
    S.set_secret("DYNADOT_API_KEY", "s3cr3t-value\n")
    text = S.env_path().read_text(encoding="utf-8")
    assert "DYNADOT_API_KEY=s3cr3t-value" in text and "# DYNADOT_API_KEY=" not in text
    monkeypatch.delenv("DYNADOT_API_KEY")
    st = S.status()
    assert st["api_keys"]["DYNADOT_API_KEY"]["set"] is True
    assert "s3cr3t" not in json.dumps(st)
    assert os.environ.get("DYNADOT_API_KEY") == "s3cr3t-value"     # chargée depuis .env


def test_explicit_environment_wins_over_user_env(isolated_home, monkeypatch):
    S.init()
    S.set_secret("GODADDY_PAT", "from-file")
    monkeypatch.setenv("GODADDY_PAT", "from-shell")
    config.load()
    assert os.environ["GODADDY_PAT"] == "from-shell"


def test_onboarding_flag(isolated_home):
    assert S.status()["onboarded"] is False
    S.mark_done()
    assert S.status()["onboarded"] is True


def test_refused_browser_fetch_skips_sale_page_reading(net, isolated_home):
    S.set_values(["domains.aftermarket.browser_fetch=false"])
    cfg = config.load()
    net.ns["gleam.ai"] = ["ns3.afternic.com", "ns4.afternic.com"]
    net.add("http://gleam.ai", ok(fixture_text("page_afternic_stub.html"), "http://gleam.ai/"))
    from wordmark_domains.net import Response
    net.add("http://gleam.ai/lander", Response(status=403, url="https://forsale.godaddy.com/forsale/gleam.ai"))
    r = Domains(net, cfg).check("gleam.ai")
    assert r.for_sale == 1 and r.price_year1 is None
    assert "désactivée" in (r.note or "")


def test_keys_are_never_written_inside_a_git_repository(tmp_path, monkeypatch):
    repo = tmp_path / "some-repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("WORDMARK_DOMAINS_HOME", str(repo / "config"))
    with pytest.raises(ValueError, match="dépôt git"):
        S.init()
    with pytest.raises(ValueError, match="dépôt git"):
        S.set_secret("DYNADOT_API_KEY", "abc")
    assert not (repo / "config" / ".env").exists()
