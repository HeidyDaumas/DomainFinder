"""Décision et classement. Version lite : le verdict marques vaut toujours
NON_VERIFIE, la décision ne dépend que des domaines prioritaires et du budget."""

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
    cost: float | None          # coût d'acquisition (année 1) si acquérable ou en vente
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
    priority_domains: int = 4                         # 1 .com+.ai | 2 .com | 3 .ai | 4 aucun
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
        return TldState(tld, "NON_VERIFIE", False, None, note="non vérifié (marque bloquante)")
    if r.available == 1:
        return TldState(tld, "REGISTRABLE", True, r.price_year1, venue="registre",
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
            note = (f"prix plancher (offre minimale du vendeur), pas un prix d'achat"
                    + (" ; au-dessus du plafond" if cap is not None and r.price_year1 > cap else " ; à négocier")
                    + (f" ; {r.note}" if r.note else ""))
        return TldState(tld, "EN_VENTE", bool(ok), r.price_year1, r.sale_venue, r.sale_url, note, r.price_kind)
    return TldState(tld, "PRIS", False, None, note=r.note)


def tiebreak(w: Word, tm: TmResult) -> float:
    """Départage seulement — pas un score de qualité. Plus court, fréquence
    moyenne, racine non saturée."""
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
        ai.acquirable, ai_ok = False, False          # le .com passe avant le .ai
        budget_note = f" ; .com + .ai = {com.cost + ai.cost:,.0f} $ > budget total {budget:,.0f} $, .ai écarté"
    v.priority_domains = 1 if com_ok and ai_ok else 2 if com_ok else 3 if ai_ok else 4
    costs = [s.cost for s in v.domains.values() if s.acquirable]
    v.priority_cost = round(sum(costs), 2) if costs and all(c is not None for c in costs) else None

    if any(s.state == "INCONNU" for s in v.domains.values()):
        v.decision, v.reason = "PENDING", "statut d'un domaine prioritaire inconnu"
        return v

    com_for_sale = bool(com and com.state == "EN_VENTE")
    if com_ok:
        v.decision, v.reason = "GO", ".com acquérable" + (" et .ai aussi" if ai_ok else "")
    elif com_for_sale:
        cap = (cfg["domains"].get("max_price_usd") or {}).get("com")
        if com.price_kind == "floor" and com.cost is not None and (cap is None or com.cost <= cap):
            v.decision, v.reason = "GO_COND", f".com en vente, plancher {com.cost:,.0f} $ sous le plafond : prix à demander, à négocier".replace(",", " ")
        else:
            v.decision, v.reason = "GO_COND", ".com en vente, prix inconnu ou au-dessus du plafond"
    elif ai_ok:
        v.decision, v.reason = "GO_COND", ".com pris, .ai acquérable"
    else:
        v.decision, v.reason = "DROP", "ni .com ni .ai acquérables"

    if w.distinctiveness == "descriptive" and v.decision in ("GO", "GO_COND"):
        v.decision = "WATCH"
        v.reason += " ; plafonné à WATCH : mot descriptif"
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
