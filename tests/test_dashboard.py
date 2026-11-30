import json

from wordmark_domains import dashboard


def _run(tmp_path, name="forge-x"):
    run = tmp_path / name
    run.mkdir()
    (run / "results.json").write_text(json.dumps({
        "theme": "forge", "config": {"domains": {"priority": ["com", "ai"], "max_price_usd": {"com": 5000, "ai": 5000}, "budget_total_usd": 8000}},
        "verdicts": [{
            "word": "anvil", "pos": "noun", "gloss": "enclume", "zipf": 3.0, "distinctiveness": "arbitrary", "distinctiveness_reason": "",
            "tm_verdict": "NON_VERIFIE", "tm_markets": {}, "tm_conflicts": [], "decision": "PENDING", "reason": "lite",
            "domains": {"com": {"tld": "com", "state": "EN_VENTE", "acquirable": True, "cost": 2500.0, "venue": "godaddy-afternic",
                                "url": "https://forsale.godaddy.com/forsale/anvil.com", "note": None, "price_kind": "buy_now"},
                        "ai": {"tld": "ai", "state": "REGISTRABLE", "acquirable": True, "cost": 165.4, "venue": "registre", "url": None, "note": None, "price_kind": "registry"}},
        }],
        "filtered": [],
    }), encoding="utf-8")
    return run


def test_build_embeds_items_and_budget(tmp_path):
    run = _run(tmp_path)
    glosses = tmp_path / "g.csv"
    glosses.write_text("word,gloss_en\nanvil,A blacksmith's anvil\n", encoding="utf-8")
    out = dashboard.build([run], tmp_path / "page.html", glosses_csv=glosses, title="Forge studio")
    html = out.read_text(encoding="utf-8")
    assert "/*__DATA__*/null" not in html and "Forge studio" in html
    payload = json.loads(html.split("const DATA = ", 1)[1].split(";\nconst STORE_KEY", 1)[0])
    assert payload["budget"] == 8000 and payload["caps"]["com"] == 5000
    it = payload["items"][0]
    assert it["w"] == "anvil" and it["gloss"] == "A blacksmith's anvil" and it["tm"] == "NON_VERIFIE"
    assert it["doms"]["com"]["kind"] == "buy_now" and it["doms"]["ai"]["state"] == "REGISTRABLE"


def test_duplicate_words_across_runs_are_kept_once(tmp_path):
    a, b = _run(tmp_path, "a"), _run(tmp_path, "b")
    payload = dashboard.collect([a, b])
    assert [i["w"] for i in payload["items"]] == ["anvil"]
