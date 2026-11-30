"""Tableau de bord autonome (un fichier HTML, interface en anglais) pour
visualiser, filtrer et classer les candidats d'un ou plusieurs passages selon
des scores pondérables : appeal, meaning, SEO, my rating (les prix sont affichés
et filtrables, jamais notés ; aucune marque n'est vérifiée).

    from wordmark_domains import dashboard
    dashboard.build(["~/wordmark-domains-runs/forge-20261130-1200"], "forge.html")

Entrée : results.json de chaque passage (verdicts[].domains[tld].state / cost /
price_kind / venue / url / note, tm_verdict, tm_markets, tm_conflicts, pos,
gloss, zipf, distinctiveness, decision, reason). Facultatif : un CSV de
métadonnées par mot (name|word, origin|field, family, rationale, risk_flag,
lexical_class), un CSV de gloses anglaises (word, gloss_en), le brief YAML
(budget, plafonds, champ du produit). Les données sont embarquées : la page
s'ouvre sans serveur ; étoiles et notes restent dans le navigateur.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from importlib import resources
from pathlib import Path

import yaml

TEMPLATE = "dashboard.html"
MARKER = "/*__DATA__*/null"


def _read_csv(path: str | Path | None) -> list[dict]:
    if not path:
        return []
    with Path(path).expanduser().open(encoding="utf-8") as f:
        return [{(k or "").strip().lower(): (v or "") for k, v in row.items()} for row in csv.DictReader(f)]


def _meta(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        word = (r.get("name") or r.get("word") or r.get("mot") or "").strip().lower()
        if not word:
            continue
        out.setdefault(word, {
            "field": r.get("origin") or r.get("field") or r.get("champ") or "",
            "family": r.get("family") or r.get("famille") or "",
            "rationale": r.get("rationale") or r.get("pourquoi") or r.get("gloss") or "",
            "risk": r.get("risk_flag") or r.get("drapeau_risque") or "",
            "lexical": r.get("lexical_class") or "common_word",
        })
    return out


def collect(runs: list[str | Path], *, names_csv=None, glosses_csv=None, brief=None,
            title: str = "Naming studio", field_fit: dict | None = None,
            field_labels: dict | None = None) -> dict:
    meta = _meta(_read_csv(names_csv))
    glosses = {r["word"].strip().lower(): r.get("gloss_en") or r.get("gloss") or "" for r in _read_csv(glosses_csv) if r.get("word")}
    brief_data = yaml.safe_load(Path(brief).expanduser().read_text(encoding="utf-8")) if brief else {}
    domains_cfg = (brief_data.get("domains") or {}) if brief_data else {}

    items, seen = [], set()
    for run in runs:
        run = Path(run).expanduser()
        d = json.loads((run / "results.json").read_text(encoding="utf-8"))
        cfg_dom = (d.get("config") or {}).get("domains") or {}
        domains_cfg = domains_cfg or cfg_dom
        for v in d["verdicts"]:
            w = v["word"]
            if w in seen:
                continue
            seen.add(w)
            m = meta.get(w, {})
            doms = {tld: {"state": s["state"], "cost": s.get("cost"), "kind": s.get("price_kind"),
                          "venue": s.get("venue"), "url": s.get("url"), "note": s.get("note")}
                    for tld, s in (v.get("domains") or {}).items()}
            items.append({
                "w": w, "pos": v.get("pos") or "",
                "gloss": glosses.get(w) or v.get("gloss") or m.get("rationale") or "",
                "field": m.get("field") or "", "family": m.get("family") or "", "risk": m.get("risk") or "",
                "lexical": m.get("lexical") or "common_word", "zipf": v.get("zipf"),
                "dist": v.get("distinctiveness") or "unknown", "distWhy": v.get("distinctiveness_reason") or "",
                "tm": v.get("tm_verdict") or "INCONNU", "tmMarkets": v.get("tm_markets") or {},
                "conflicts": [{"name": c["name"], "office": c["office"], "classes": c.get("classes") or [],
                               "match": c["match"], "status": c.get("status")} for c in (v.get("tm_conflicts") or [])[:6]],
                "doms": doms, "decision": v.get("decision"), "reason": v.get("reason") or "", "run": run.name,
            })
    return {
        "title": title,
        "generated": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "budget": domains_cfg.get("budget_total_usd"),
        "caps": domains_cfg.get("max_price_usd") or {},
        "field": ((brief_data or {}).get("project") or {}).get("field", "").strip() if brief_data else "",
        "fieldFit": field_fit or {},
        "fieldLabels": field_labels or {},
        "items": items,
    }


def render(payload: dict) -> str:
    template = resources.files("wordmark_domains").joinpath(TEMPLATE).read_text(encoding="utf-8")
    assert MARKER in template, "gabarit sans marqueur de données"
    return template.replace(MARKER, json.dumps(payload, ensure_ascii=False))


def build(runs: list[str | Path], out: str | Path, *, names_csv=None, glosses_csv=None, brief=None,
          title: str = "Naming studio", field_fit: dict | None = None, field_labels: dict | None = None) -> Path:
    payload = collect(runs, names_csv=names_csv, glosses_csv=glosses_csv, brief=brief, title=title,
                      field_fit=field_fit, field_labels=field_labels)
    out = Path(out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(payload), encoding="utf-8")
    return out


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--run", action="append", required=True, help="répertoire d'un passage (results.json), répétable")
    p.add_argument("--out", required=True, help="fichier HTML à écrire")
    p.add_argument("--names", help="CSV de métadonnées par mot (name/word, origin/field, family, rationale, risk_flag)")
    p.add_argument("--glosses", help="CSV word,gloss_en : définitions anglaises")
    p.add_argument("--brief", help="brief YAML (budget_total_usd, max_price_usd, project.field)")
    p.add_argument("--title", default="Naming studio")
    p.add_argument("--open", action="store_true", help="ouvre la page dans le navigateur par défaut")


def main_from_args(args: argparse.Namespace) -> int:
    out = build(args.run, args.out, names_csv=args.names, glosses_csv=args.glosses, brief=args.brief, title=args.title)
    print(f"dashboard → {out}")
    if getattr(args, "open", False):
        import webbrowser
        webbrowser.open(out.resolve().as_uri())
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="wordmark-domains dashboard", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    add_arguments(ap)
    return main_from_args(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
