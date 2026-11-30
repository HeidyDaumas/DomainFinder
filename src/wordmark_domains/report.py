"""Sorties d'un passage : report.md, ranking.csv, words.csv, results.json."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from .decide import Verdict
from .engine import Run


STATE_LABEL = {"REGISTRABLE": "libre", "EN_VENTE": "en vente", "PRIS": "pris",
               "INCONNU": "inconnu", "NON_VERIFIE": "—"}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "theme"


def output_dir(run: Run, base: str | Path | None = None) -> Path:
    base = Path(base or run.cfg.get("output", {}).get("dir", "~/wordmark-domains-runs")).expanduser()
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return base / f"{slugify(run.theme)}-{stamp}"


def money(x: float | None) -> str:
    return "?" if x is None else f"{x:,.0f} $".replace(",", " ")


def dom_cell(v: Verdict, tld: str) -> str:
    s = v.domains.get(tld)
    if s is None:
        return ""
    label = STATE_LABEL.get(s.state, s.state)
    if s.state == "REGISTRABLE":
        return f"libre · {money(s.cost)}"
    if s.state == "EN_VENTE":
        venue = f" ({s.venue})" if s.venue else ""
        if s.price_kind == "floor":
            return f"en vente{venue} · plancher {money(s.cost)} ✗"
        return f"en vente{venue} · {money(s.cost)}" + ("" if s.acquirable else " ✗")
    return label


LITE_DISCLAIMER = (
    "> **Aucune marque n'a été vérifiée.** Un nom dont les domaines sont libres peut très "
    "bien être déjà déposé comme marque. Avant d'investir, faire vérifier la shortlist "
    "(bases INPI, EUIPO, USPTO) par un conseil en propriété industrielle. Rien ici ne dit "
    "qu'un nom est « juridiquement disponible »."
)


def is_lite(run: Run) -> bool:
    """Toujours vrai dans wordmark-domains : aucune marque n'est vérifiée."""
    return True


def markdown(run: Run, out: Path) -> str:
    cfg = run.cfg
    pri = cfg["domains"]["priority"]
    kept = [w for w in run.words if not w.rejected]
    rejected = [w for w in run.words if w.rejected]
    ranked = [v for v in run.verdicts if v.rank]
    drops = [v for v in run.verdicts if v.decision == "DROP"]
    pending = [v for v in run.verdicts if v.decision == "PENDING"]
    caps = cfg["domains"].get("max_price_usd") or {}
    lite = is_lite(run)

    title = f"# Domaines « {run.theme} » — {run.started_at[:10]}"
    markets_line = "- Marques : **non vérifiées** (wordmark-domains ne vérifie aucune marque)"
    sources = "DNS + RDAP (domaines), pages d'accueil (indice de vente), grille Porkbun (prix registre)"
    legend = ""
    lines = [title, "", LITE_DISCLAIMER, "",
             "## Paramètres", "",
             markets_line,
             f"- Domaines prioritaires : {', '.join('.' + t for t in pri)} — plafond marché secondaire : "
             + ", ".join(f".{t} {money(caps.get(t))}" for t in pri),
             f"- Produit (test de descriptivité) : {cfg.get('project', {}).get('field') or 'non précisé'}",
             f"- Mots : {len(run.words)} reçus, {len(kept)} passés au crible, {len(rejected)} filtrés"
             + ("" if (cfg.get("names") or {}).get("filters", True) else
                " (filtres de mots désactivés : seuls les caractères invalides et les doublons sont écartés)"),
             f"- Sources : {sources}",
             f"- {run.net_calls} requêtes réseau, {run.cache_hits} réponses du cache, {run.duration_s} s",
             "", legend +
             "« ✗ » : en vente mais prix inconnu, au-dessus du plafond, ou simple plancher "
             "(offre minimale du vendeur sur un lander « demande de prix » : pas un prix d'achat).", "",
             "## Classement", ""]
    if ranked:
        head = ["#", "Mot", "Nature", "Décision"] + \
               [f".{t}" for t in pri] + ["Coût prioritaire", "Raison"]
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for v in ranked:
            row = [str(v.rank), f"**{v.word}**", v.pos, v.decision] + \
                  [dom_cell(v, t) for t in pri] + [money(v.priority_cost), v.reason]
            lines.append("| " + " | ".join(row) + " |")
    else:
        lines.append("Aucun mot classé GO, GO_COND ou WATCH.")

    lines += ["", "## Écartés", ""]
    lines += [f"- **{v.word}** — {v.reason}" for v in drops] or ["Aucun."]
    if pending:
        lines += ["", "## En attente (données incomplètes, relancer plus tard)", ""]
        lines += [f"- **{v.word}** — {v.reason}" for v in pending]
    lines += ["", "## Filtrés avant screening (aucune requête dépensée)", ""]
    lines += [f"- {w.word} — {w.rejected}" for w in rejected] or ["Aucun."]
    tm_bullets = ["- **Marques** : **non vérifiées**. Faire vérifier la shortlist (INPI, EUIPO, "
                  "tmsearch.uspto.gov) par un conseil avant d'acheter un domaine."]
    lines += ["", "## À vérifier avant d'investir", "", *tm_bullets,
              "- **Domaines en vente** : un prix affiché n'est pas garanti. Passer par un service "
              "d'entiercement (escrow) et vérifier le titulaire en RDAP.",
              "- **Domaines libres** : prix registre standard ; un tarif premium reste possible "
              "(à voir chez le registrar). Le .ai se prend pour deux ans minimum.",
              "- **Descriptivité** : "
              + ("estimée par l'IA ou l'heuristique, à faire confirmer."
                 if cfg.get("project", {}).get("field") else
                 "non testée (aucun produit précisé) ; seuls les adjectifs élogieux sont repérés."),
              "", f"Fichiers : `{out}`"]
    return "\n".join(lines) + "\n"


def write_dashboard(runs: list[str | Path], out: str | Path, **kw) -> Path | None:
    """Interface HTML autonome (module dashboard, une seule page, sans serveur).
    None si le module n'est pas encore installé dans cette version du paquet."""
    try:
        from . import dashboard
    except ImportError:
        return None
    return Path(dashboard.build([str(r) for r in runs], str(out),
                                names_csv=kw.get("names_csv"), glosses_csv=kw.get("glosses_csv"),
                                brief=kw.get("brief"), title=kw.get("title") or "Naming studio"))


def write(run: Run, base: str | Path | None = None) -> Path:
    out = output_dir(run, base)
    out.mkdir(parents=True, exist_ok=True)
    pri = run.cfg["domains"]["priority"]

    with (out / "ranking.csv").open("w", newline="", encoding="utf-8") as f:
        cols = ["rank", "word", "pos", "decision", "reason"] + \
               [c for t in pri for c in (f"{t}_state", f"{t}_cost", f"{t}_venue", f"{t}_url")] + \
               ["priority_domains", "priority_cost", "en_common_word", "distinctiveness",
                "zipf", "tiebreak_score"]
        wr = csv.writer(f)
        wr.writerow(cols)
        for v in run.verdicts:
            row = [v.rank or "", v.word, v.pos, v.decision, v.reason]
            for t in pri:
                s = v.domains[t]
                row += [s.state, "" if s.cost is None else s.cost, s.venue or "", s.url or ""]
            row += [v.priority_domains, "" if v.priority_cost is None else v.priority_cost,
                    int(v.en_common_word), v.distinctiveness, v.zipf, v.tiebreak_score]
            wr.writerow(row)

    with (out / "words.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(run.words[0].to_dict()) if run.words else ["word"])
        wr.writeheader()
        for w in run.words:
            wr.writerow(w.to_dict())

    (out / "results.json").write_text(json.dumps({
        "theme": run.theme, "started_at": run.started_at, "duration_s": run.duration_s,
        "mode": "lite" if is_lite(run) else "full",
        "net_calls": run.net_calls, "cache_hits": run.cache_hits,
        "config": {k: run.cfg[k] for k in ("domains", "ranking", "project")
                   if k in run.cfg},
        "verdicts": [v.to_dict() for v in run.verdicts],
        "filtered": [w.to_dict() for w in run.words if w.rejected],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    (out / "report.md").write_text(markdown(run, out), encoding="utf-8")
    return out
