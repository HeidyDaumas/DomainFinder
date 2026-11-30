"""Decision and ranking. Lite version: the trademark verdict is always
NON_VERIFIE, so the decision depends only on the priority domains and the budget."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .domains import DomainResult
from .models import TmResult
from .words import Word

DECISION_RANK = {"GO": 0, "GO_COND": 1, "WATCH": 2, "PENDING": 3, "DROP": 4}


@dataclass
class TldState:
    tld: str
    state: str                  # REGISTRABLE | EN_VENTE | PRIS | INCONNU | NON_VERIFIE
    acquirable: bool
    cost: float | None          # acquisition cost (year 1) if acquirable or for sale
    venue: str | None = None
    url: str | None = None
    note: str | None = None
    price_kind: str | None = None   # registry | buy_now | listing | floor


@dataclass
class Verdict:
    word: str
    pos: str
    gloss: str
    zipf: float | None
    distinctiveness: str
    distinctiveness_reason: str
    tm_verdict: str
    tm_markets: dict
    tm_conflicts: list
    domains: dict = field(default_factory=dict)      # tld -> TldState
    priority_domains: int = 4                         # 1 .com+.ai | 2 .com | 3 .ai | 4 none
    priority_cost: float | None = None
    en_common_word: bool = False
    tiebreak_score: float = 0.0
    decision: str = "PENDING"
    reason: str = ""
    rank: int | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["domains"] = {k: asdict(v) for k, v in self.domains.items()}
        return d


def tld_state(r: DomainResult | None, tld: str, cfg: dict) -> TldState:
    dom = cfg["domains"]
    if r is None:
        return TldState(tld, "NON_VERIFIE", False, None, note="not checked (blocking trademark)")
    if r.available == 1:
        return TldState(tld, "REGISTRABLE", True, r.price_year1, venue="registry",
                        note=r.note)
    if r.available is None:
        return TldState(tld, "INCONNU", False, None, note=r.error)
    if r.for_sale == 1:
        cap = (dom.get("max_price_usd") or {}).get(tld)
        floor = r.price_kind == "floor"
        ok = (dom.get("allow_aftermarket", True) and r.price_year1 is not None
              and (cap is None or r.price_year1 <= cap) and not floor)
        note = r.note
        if floor and r.price_year1 is not None:
            note = (f"floor price (seller's minimum offer), not a purchase price"
                    + ("; above the cap" if cap is not None and r.price_year1 > cap else "; to negotiate")
                    + (f"; {r.note}" if r.note else ""))
        return TldState(tld, "EN_VENTE", bool(ok), r.price_year1, r.sale_venue, r.sale_url, note, r.price_kind)
    return TldState(tld, "PRIS", False, None, note=r.note)


def tiebreak(w: Word, tm: TmResult) -> float:
    """Tie-break only, not a quality score. Favours shorter words, mid
    frequency and roots that tech names have not worn out."""
    score = 100.0
    score -= 5 * max(0, len(w.word) - 6)
    if w.zipf is not None:
        score -= 10 * abs(w.zipf - 3.5)
    score -= 15 if w.saturated else 0
    return round(score, 1)


def decide(w: Word, tm: TmResult, domain_results: dict[str, DomainResult | None], cfg: dict) -> Verdict:
    priority = list(cfg["domains"]["priority"])
    v = Verdict(word=w.word, pos=w.pos, gloss=w.gloss, zipf=w.zipf,
                distinctiveness=w.distinctiveness, distinctiveness_reason=w.distinctiveness_reason,
                tm_verdict=tm.verdict, tm_markets=tm.markets,
                tm_conflicts=[c.to_dict() for c in tm.conflicts])
    v.domains = {t: tld_state(domain_results.get(t), t, cfg) for t in priority}
    v.tiebreak_score = tiebreak(w, tm)
    poses = set(w.pos.split(","))
    v.en_common_word = bool(poses & set(cfg["names"]["pos"])) and \
        w.distinctiveness not in ("generic", "descriptive")

    com, ai = v.domains.get("com"), v.domains.get("ai")
    com_ok, ai_ok = bool(com and com.acquirable), bool(ai and ai.acquirable)
    budget_note = ""
    budget = cfg["domains"].get("budget_total_usd")
    if budget and com_ok and ai_ok and com.cost is not None and ai.cost is not None \
            and com.cost + ai.cost > budget:
        ai.acquirable, ai_ok = False, False          # .com takes priority over .ai
        budget_note = f"; .com + .ai = ${com.cost + ai.cost:,.0f} > total budget ${budget:,.0f}, .ai dropped"
    v.priority_domains = 1 if com_ok and ai_ok else 2 if com_ok else 3 if ai_ok else 4
    costs = [s.cost for s in v.domains.values() if s.acquirable]
    v.priority_cost = round(sum(costs), 2) if costs and all(c is not None for c in costs) else None

    if any(s.state == "INCONNU" for s in v.domains.values()):
        v.decision, v.reason = "PENDING", "status of a priority domain is unknown"
        return v

    com_for_sale = bool(com and com.state == "EN_VENTE")
    if com_ok:
        v.decision, v.reason = "GO", ".com acquirable" + (" and .ai too" if ai_ok else "")
    elif com_for_sale:
        cap = (cfg["domains"].get("max_price_usd") or {}).get("com")
        if com.price_kind == "floor" and com.cost is not None and (cap is None or com.cost <= cap):
            v.decision, v.reason = "GO_COND", f".com for sale, floor ${com.cost:,.0f} under the cap: price on request, to negotiate"
        else:
            v.decision, v.reason = "GO_COND", ".com for sale, price unknown or above the cap"
    elif ai_ok:
        v.decision, v.reason = "GO_COND", ".com taken, .ai acquirable"
    else:
        v.decision, v.reason = "DROP", "neither .com nor .ai acquirable"

    if w.distinctiveness == "descriptive" and v.decision in ("GO", "GO_COND"):
        v.decision = "WATCH"
        v.reason += "; capped at WATCH: descriptive word"
    v.reason += budget_note
    return v


def rank(verdicts: list[Verdict], cfg: dict) -> list[Verdict]:
    order = cfg["ranking"]["order"]

    def key(v: Verdict):
        parts = []
        for k in order:
            if k == "decision":
                parts.append(DECISION_RANK[v.decision])
            elif k == "en_common_word":
                parts.append(0 if v.en_common_word else 1)
            elif k == "priority_domains":
                parts.append(v.priority_domains)
            elif k == "priority_cost":
                parts.append((v.priority_cost is None, v.priority_cost or 0.0))
            elif k == "tiebreak_score":
                parts.append(-v.tiebreak_score)
        parts.append(v.word)
        return parts

    ordered = sorted(verdicts, key=key)
    position = 0
    for v in ordered:
        if v.decision in ("GO", "GO_COND", "WATCH"):
            position += 1
            v.rank = position
    return ordered
