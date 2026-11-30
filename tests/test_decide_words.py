from wordmark_domains import words as W
from wordmark_domains.decide import decide, rank
from wordmark_domains.domains import DomainResult
from wordmark_domains.models import TmResult


def tm():
    return TmResult(word="x")


def dom(tld, *, available=1, for_sale=None, price=11.81):
    return DomainResult(domain=f"x.{tld}", tld=tld, available=available, method="rdap",
                        for_sale=for_sale, price_year1=price)


def word(w="anvil", pos="noun", dist="unknown"):
    return W.Word(word=w, pos=pos, distinctiveness=dist, zipf=3.0)


def test_decision_table(cfg):
    free = {"com": dom("com"), "ai": dom("ai", price=165.4)}
    assert decide(word(), tm(), free, cfg).decision == "GO"
    sale_unknown = {"com": dom("com", available=0, for_sale=1, price=None), "ai": dom("ai", available=0, for_sale=0)}
    assert decide(word(), tm(), sale_unknown, cfg).decision == "GO_COND"
    over_cap = {"com": dom("com", available=0, for_sale=1, price=90000), "ai": dom("ai", available=0, for_sale=0)}
    assert decide(word(), tm(), over_cap, cfg).decision == "GO_COND"
    ai_only = {"com": dom("com", available=0, for_sale=0), "ai": dom("ai")}
    assert decide(word(), tm(), ai_only, cfg).decision == "GO_COND"
    none = {"com": dom("com", available=0, for_sale=0), "ai": dom("ai", available=0, for_sale=0)}
    assert decide(word(), tm(), none, cfg).decision == "DROP"
    unknown_dom = {"com": dom("com", available=None), "ai": dom("ai")}
    assert decide(word(), tm(), unknown_dom, cfg).decision == "PENDING"


def test_total_budget_keeps_com_drops_ai(cfg):
    cfg["domains"]["budget_total_usd"] = 4000
    doms = {"com": dom("com", available=0, for_sale=1, price=3500), "ai": dom("ai", available=0, for_sale=1, price=900)}
    v = decide(word(), tm(), doms, cfg)
    assert v.decision == "GO" and v.priority_domains == 2 and v.priority_cost == 3500
    assert "total budget" in v.reason


def test_descriptive_is_capped_at_watch(cfg):
    free = {"com": dom("com"), "ai": dom("ai")}
    v = decide(word(dist="descriptive"), tm(), free, cfg)
    assert v.decision == "WATCH" and not v.en_common_word


def test_ranking_common_words_then_both_domains_then_price(cfg):
    both_cheap = decide(word("anvil"), tm(), {"com": dom("com"), "ai": dom("ai", price=165.4)}, cfg)
    both_dear = decide(word("ember"), tm(), {"com": dom("com", available=0, for_sale=1, price=3000),
                                             "ai": dom("ai", price=165.4)}, cfg)
    com_only = decide(word("quench"), tm(), {"com": dom("com"), "ai": dom("ai", available=0, for_sale=0)}, cfg)
    not_word = decide(word("zorbix", pos="unknown"), tm(), {"com": dom("com"), "ai": dom("ai", price=165.4)}, cfg)
    order = [v.word for v in rank([not_word, com_only, both_dear, both_cheap], cfg)]
    assert order == ["anvil", "ember", "quench", "zorbix"]
    assert both_cheap.rank == 1 and both_cheap.priority_cost == 177.21


def test_filters(cfg):
    cfg["project"]["field_keywords"] = ["gesture"]
    ws = W.apply_filters(W.parse([
        {"word": "anvil", "pos": "noun"}, {"word": "anvil", "pos": "noun"},
        {"word": "x-ray", "pos": "noun"}, {"word": "cat", "pos": "noun"},
        {"word": "swift", "pos": "adj"}, {"word": "smart", "pos": "adj"}, {"word": "gestures", "pos": "noun"},
        {"word": "quickly", "pos": "adverb"}, {"word": "the", "pos": "noun"},
    ]), cfg)
    by = {}
    for w in ws:
        by.setdefault(w.word, []).append(w)
    assert by["anvil"][0].rejected is None and by["anvil"][1].rejected == "duplicate"
    assert by["x-ray"][0].rejected and by["cat"][0].rejected          # characters, length
    assert by["swift"][0].distinctiveness == "descriptive"            # laudatory
    assert "Zipf" in by["smart"][0].rejected                          # too frequent
    assert by["gestures"][0].distinctiveness == "descriptive"         # product keyword
    assert "part of speech" in by["quickly"][0].rejected
    assert by["anvil"][0].zipf is not None


def test_parse_text_and_pos_aliases(tmp_path):
    p = tmp_path / "words.txt"
    p.write_text("# forge theme\nanvil\ntemper\n", encoding="utf-8")
    assert [w.word for w in W.parse(p)] == ["anvil", "temper"]
    c = tmp_path / "words.csv"
    c.write_text("word,pos\nforge,n/v\nmolten,adj\n", encoding="utf-8")
    assert [w.pos for w in W.parse(c)] == ["noun,verb", "adjective"]
