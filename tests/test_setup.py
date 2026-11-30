"""Onboarding: user folder, preferences, keys, status without secrets."""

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
    assert cfg["domains"]["aftermarket"]["ns_patterns"]          # the other defaults are kept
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
    assert os.environ.get("DYNADOT_API_KEY") == "s3cr3t-value"     # loaded from .env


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
    assert "disabled" in (r.note or "")


def test_keys_are_never_written_inside_a_git_repository(tmp_path, monkeypatch):
    repo = tmp_path / "some-repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("WORDMARK_DOMAINS_HOME", str(repo / "config"))
    with pytest.raises(ValueError, match="git repository"):
        S.init()
    with pytest.raises(ValueError, match="git repository"):
        S.set_secret("DYNADOT_API_KEY", "abc")
    assert not (repo / "config" / ".env").exists()


def _fake_clipboard(monkeypatch, text):
    cleared = []
    monkeypatch.setattr(S, "read_clipboard", lambda: (text, "pbpaste"))
    monkeypatch.setattr(S, "clear_clipboard", lambda tool: cleared.append(tool) or True)
    return cleared


def test_key_from_clipboard_is_saved_never_printed_and_cleared(isolated_home, monkeypatch, capsys):
    from wordmark_domains import cli
    token = "gd_pat_" + "a1b2c3d4" * 3
    cleared = _fake_clipboard(monkeypatch, token + "\n")
    assert cli.main(["setup", "key", "GODADDY_PAT", "--from-clipboard"]) == 0
    out = capsys.readouterr()
    assert token not in out.out + out.err
    assert "clipboard cleared" in out.out
    assert cleared == ["pbpaste"]
    assert f"GODADDY_PAT={token}" in S.env_path().read_text(encoding="utf-8")


def test_clipboard_that_is_not_the_key_is_refused(isolated_home, monkeypatch, capsys):
    from wordmark_domains import cli
    _fake_clipboard(monkeypatch, "some text I copied earlier")
    assert cli.main(["setup", "key", "DYNADOT_API_KEY", "--from-clipboard"]) == 2
    _fake_clipboard(monkeypatch, "abcdefgh12345678")             # no gd_pat_ prefix
    assert cli.main(["setup", "key", "GODADDY_PAT", "--from-clipboard"]) == 2
    assert "should start with gd_pat_" in capsys.readouterr().err
    assert not S.env_path().exists() or "GODADDY_PAT=abc" not in S.env_path().read_text(encoding="utf-8")
