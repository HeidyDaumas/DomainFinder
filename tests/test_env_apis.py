import os

from wordmark_domains import apicheck, env


def test_env_load_does_not_override(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# commentaire\nGODADDY_PAT=abc\nexport DYNADOT_API_KEY='k1'\nEMPTY=\n", encoding="utf-8")
    monkeypatch.setenv("GODADDY_PAT", "already")
    monkeypatch.delenv("DYNADOT_API_KEY", raising=False)
    monkeypatch.delenv("EMPTY", raising=False)
    added = env.load(f)
    assert added == ["DYNADOT_API_KEY"] and os.environ["GODADDY_PAT"] == "already" and os.environ["DYNADOT_API_KEY"] == "k1"
    assert "EMPTY" not in os.environ


def test_apicheck_reports_absent_keys(net, monkeypatch):
    monkeypatch.delenv("GODADDY_PAT", raising=False)
    monkeypatch.delenv("DYNADOT_API_KEY", raising=False)
    checks = {c.name: c for c in apicheck.run(net)}
    assert checks["Grille Porkbun (sans clé)"].status == "OK"
    assert checks["GoDaddy v3 (GODADDY_PAT)"].status == "ABSENT"
    assert checks["Dynadot v3 (DYNADOT_API_KEY)"].status == "ABSENT"
