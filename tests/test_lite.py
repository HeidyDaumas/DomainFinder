"""Domaines et prix seuls : aucune requête de marque, filtres de mots par défaut."""

import json

import pytest
from conftest import fixture_text, ok

from wordmark_domains import config, engine, report
from wordmark_domains import words as W
from wordmark_domains.net import Response

RDAP_COM = "https://rdap.verisign.com/com/v1/domain/"
RDAP_AI = "https://rdap.identitydigital.services/rdap/domain/"


@pytest.fixture
def lite_cfg(tmp_path):
    return config.load(None, **{"output.dir": str(tmp_path)})


@pytest.fixture(autouse=True)
def no_api_keys(monkeypatch):
    for var in ("DYNADOT_API_KEY", "GODADDY_PAT"):
        monkeypatch.delenv(var, raising=False)


def routes(net):
    # lunar : .com libre, .ai en vente sur Spaceship (prix lisible en JSON-LD)
    net.add(RDAP_COM + "lunar.com", Response(status=404, url=""))
    net.ns["lunar.ai"] = ["launch1.spaceship.net", "launch2.spaceship.net"]
    net.add("http://lunar.ai", ok(fixture_text("page_spaceship_forsale.html"), "http://lunar.ai/"))
    # ember : .com pris (site actif), .ai libre
    net.ns["ember.com"] = ["ns1.example.net"]
    net.add("http://ember.com", ok("<html>Ember, the framework</html>", "https://ember.com/"))
    net.add(RDAP_AI + "ember.ai", Response(status=404, url=""))


def test_lite_run_sends_no_trademark_request_and_ranks_by_domains(net, lite_cfg):
    routes(net)
    run = engine.screen(W.parse([{"word": "lunar", "pos": "adjective"},
                                 {"word": "ember", "pos": "noun"}]), lite_cfg, "lite test", net=net)
    assert not any("tmdn.org" in url for _, url, _ in net.log)
    by = {v.word: v for v in run.verdicts}
    assert by["lunar"].tm_verdict == "NON_VERIFIE" and by["lunar"].tm_markets == {}
    assert by["lunar"].decision == "GO"                 # .com libre ; .ai au-dessus du plafond
    assert by["ember"].decision == "GO_COND"            # .com pris, .ai libre
    assert [v.word for v in run.verdicts if v.rank] == ["lunar", "ember"]


def test_lite_report_says_trademarks_were_not_checked(net, lite_cfg, tmp_path):
    routes(net)
    run = engine.screen(W.parse([{"word": "lunar", "pos": "adjective"}]), lite_cfg, "lite test", net=net)
    out = report.write(run, tmp_path)
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "Aucune marque n'a été vérifiée" in md
    assert "Détail des conflits de marque" not in md
    assert "| Marques |" not in md
    data = json.loads((out / "results.json").read_text(encoding="utf-8"))
    assert data["mode"] == "lite"
    assert data["verdicts"][0]["tm_verdict"] == "NON_VERIFIE"


def test_lite_filters_words_by_default(lite_cfg):
    ws = engine.prepare_words(W.parse([{"word": "smart", "pos": "adjective"},
                                       {"word": "supercalifragilistic"}]), lite_cfg)
    assert not W.kept(ws)


def test_no_filter_keeps_every_word_except_invalid_or_duplicate(lite_cfg):
    lite_cfg["names"]["filters"] = False
    ws = engine.prepare_words(W.parse([
        {"word": "smart", "pos": "adjective"},       # élogieux et trop fréquent : gardé sans filtre
        {"word": "supercalifragilistic"},            # trop long pour le filtre complet : gardé
        {"word": "zxqv"},                            # hors lexique : gardé
        {"word": "smart"},                           # doublon : écarté
    ]), lite_cfg)
    assert [w.word for w in W.kept(ws)] == ["smart", "supercalifragilistic", "zxqv"]
    assert ws[3].rejected == "doublon"
    assert ws[0].zipf is not None and ws[0].distinctiveness == "unknown"
