"""Commande `wordmark-domains` : noms de marque tirés de mots anglais courants,
.com et .ai (libre, en vente, prix), classement et interface. Aucune marque
n'est vérifiée.

  wordmark-domains setup   [init|set|key|done] [--json]   onboarding : préférences, clés d'API, état
  wordmark-domains filter  --words mots.csv              filtres de mots seulement (gratuit, sans réseau)
  wordmark-domains search  --theme mer --words mots.csv  domaines et prix, classement, rapport, interface
  wordmark-domains check   ember                         un seul mot, résultat JSON
  wordmark-domains dashboard --run DIR [--run DIR…]      interface HTML sur un ou plusieurs passages
  wordmark-domains apis                                  quelles sources de prix sont actives
  wordmark-domains config                                configuration effective
  wordmark-domains mcp     [--http --port 8765]          serveur MCP (ChatGPT, Claude Code, Codex)

Pour un agent : `--json` sur setup, filter, search ; check rend toujours du JSON.
Les clés d'API se lisent dans l'environnement ou dans ~/.config/wordmark-domains/.env,
jamais dans le dossier du projet.
"""

from __future__ import annotations

import argparse
import json
import sys

import yaml

from . import apicheck
from . import setup as S
from . import config as C
from . import engine, report
from . import words as W


def _cfg(args) -> dict:
    over = {}
    if getattr(args, "tlds", None):
        over["domains.priority"] = [t.strip().lower().lstrip(".") for t in args.tlds.split(",")]
    if getattr(args, "field", None):
        over["project.field"] = args.field
    if getattr(args, "field_keywords", None):
        over["project.field_keywords"] = [k.strip() for k in args.field_keywords.split(",")]
    if getattr(args, "budget_total", None):
        over["domains.budget_total_usd"] = args.budget_total
    if getattr(args, "no_filter", False):
        over["names.filters"] = False           # aucun filtre de mots (option)
    cfg = C.load(getattr(args, "config", None), **over)
    for item in getattr(args, "max_price", None) or []:
        tld, _, price = item.partition("=")
        cfg["domains"].setdefault("max_price_usd", {})[tld.strip().lstrip(".")] = float(price)
    return cfg


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help="YAML de surcharge (mêmes clés que defaults.yaml)")
    p.add_argument("--tlds", help="domaines prioritaires, ex. com,ai")
    p.add_argument("--field", help="ce que fait le produit (pour écarter les mots qui le décrivent)")
    p.add_argument("--field-keywords", help="mots qui décrivent le produit, séparés par des virgules")
    p.add_argument("--max-price", action="append", metavar="TLD=USD",
                   help="plafond marché secondaire, ex. --max-price com=3000")
    p.add_argument("--budget-total", type=float, metavar="USD",
                   help="budget total .com + .ai ; au-delà, le .ai est écarté")


def cmd_filter(args) -> int:
    cfg = _cfg(args)
    ws = W.apply_filters(W.parse(args.words), cfg, use_zipf=not args.no_zipf)
    kept = W.kept(ws)
    if args.json:
        print(json.dumps([w.to_dict() for w in ws], ensure_ascii=False, indent=2))
    else:
        print(f"{len(kept)} retenus / {len(ws)} reçus")
        for w in ws:
            mark = "  ok " if not w.rejected else "  -- "
            print(f"{mark}{w.word:<12} {w.pos:<16} zipf={w.zipf} {w.distinctiveness:<11} {w.rejected or ''}")
    return 0


def cmd_search(args) -> int:
    cfg = _cfg(args)
    ws = W.parse(args.words)
    if args.limit:
        ws = ws[: args.limit]

    def progress(done: int, total: int, word: str) -> None:
        if not args.quiet:
            print(f"[{done}/{total}] {word}", file=sys.stderr, flush=True)

    net = engine.make_net(cfg, use_cache=not args.no_cache)
    run = engine.screen(ws, cfg, args.theme, net=net, workers=args.workers,
                        progress=progress, use_zipf=not args.no_zipf)
    out = report.write(run, args.out)
    page = None if args.no_dashboard else report.write_dashboard([out], out / "dashboard.html", title=args.theme)
    ranked = [v for v in run.verdicts if v.rank]
    pri = cfg["domains"]["priority"]
    if args.json:                          # sortie pour un agent : rien d'autre sur stdout
        print(json.dumps({
            "output_dir": str(out), "report": str(out / "report.md"),
            "dashboard": str(page) if page else None, "trademarks_checked": False,
            "counts": {"received": len(run.words), "filtered": sum(bool(w.rejected) for w in run.words),
                       "ranked": len(ranked),
                       "dropped": sum(v.decision == "DROP" for v in run.verdicts),
                       "pending": sum(v.decision == "PENDING" for v in run.verdicts)},
            "ranking": [{"rank": v.rank, "word": v.word, "pos": v.pos, "decision": v.decision,
                         "reason": v.reason, "priority_cost_usd": v.priority_cost,
                         **{t: {"state": v.domains[t].state, "cost_usd": v.domains[t].cost,
                                "price_kind": v.domains[t].price_kind, "venue": v.domains[t].venue,
                                "url": v.domains[t].url} for t in pri}}
                        for v in ranked[: args.top]],
            "duration_s": run.duration_s,
        }, ensure_ascii=False, indent=2))
        return 0
    print("\nAucune marque vérifiée : faire vérifier la shortlist avant d'acheter.")
    print(f"{len(ranked)} mots classés, rapport : {out / 'report.md'}")
    if page:
        print(f"interface : {page}")
    for v in ranked[: args.top]:
        cells = "  ".join(f".{t}={report.dom_cell(v, t)}" for t in pri)
        print(f"{v.rank:>3}. {v.word:<12} {v.decision:<8} {cells}")
    return 0


def cmd_check(args) -> int:
    cfg = _cfg(args)
    ws = W.apply_filters(W.parse([{"word": args.word, "pos": args.pos or ""}]), cfg, use_zipf=True)
    w = ws[0]
    w.rejected = None                     # un mot demandé explicitement est vérifié quand même
    net = engine.make_net(cfg, use_cache=not args.no_cache)
    v = engine.screen_one(w, cfg, engine.Domains(net, cfg))
    print(json.dumps(v.to_dict(), ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_config(args) -> int:
    print(yaml.safe_dump(_cfg(args), allow_unicode=True, sort_keys=False))
    return 0


def cmd_apis(args) -> int:
    net = engine.make_net(C.load(), use_cache=True)
    checks = apicheck.run(net)
    width = max(len(c.name) for c in checks)
    for c in checks:
        print(f"{c.status:<7} {c.name:<{width}}  {c.detail}")
    if ip := apicheck.public_ip(net):
        print(f"\nIP publique vue par les API : {ip} (à autoriser côté Dynadot, Tools → API)")
    return 0 if all(c.status != "KO" for c in checks) else 1


def _money(x) -> str:
    return "—" if x is None else f"{float(x):,.0f} $".replace(",", " ")


def cmd_setup(args) -> int:
    action, rest = args.action, args.values
    if action == "init":
        info = S.init()
        print(f"dossier : {info['home']}")
        for f in info["created"]:
            print(f"  créé : {f}")
        if not info["created"]:
            print("  rien à créer, tout existe déjà")
        return 0
    if action == "set":
        if not rest:
            print("usage : wordmark-domains setup set clé.pointée=valeur [...]", file=sys.stderr)
            return 2
        try:
            applied = S.set_values(rest)
        except ValueError as e:
            print(f"refusé : {e}", file=sys.stderr)
            return 2
        for k, v in applied.items():
            print(f"{k} = {v!r}")
        print(f"→ {S.config_path()}")
        return 0
    if action == "key":
        if len(rest) != 1:
            print("usage : wordmark-domains setup key NOM   (valeur saisie masquée, ou lue sur l'entrée standard)",
                  file=sys.stderr)
            return 2
        name = rest[0]
        if sys.stdin.isatty():
            import getpass
            value = getpass.getpass(f"{name} (saisie masquée) : ")
        else:
            value = sys.stdin.readline()
        try:
            S.set_secret(name, value)
        except ValueError as e:
            print(f"refusé : {e}", file=sys.stderr)
            return 2
        print(f"{name} enregistrée dans {S.env_path()} (valeur non affichée)")
        return 0
    if action == "done":
        print(f"onboarding terminé : {S.mark_done()}")
        return 0

    # état (défaut)
    ip = None
    if args.ip:
        ip = apicheck.public_ip(engine.make_net(C.load(), use_cache=False))
    st = S.status(public_ip=ip)
    if args.json:
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0
    yes = lambda b: "oui" if b else "non"  # noqa: E731
    print(f"Dossier        : {st['home']}")
    print(f"  config.yaml  : {yes(st['config_exists'])}   .env : {yes(st['env_exists'])}"
          + ("" if st["env_private"] is None else f" ({'privé' if st['env_private'] else 'LISIBLE PAR D AUTRES : chmod 600'})"))
    print(f"Onboarding     : {'fait le ' + st['onboarded_at'] if st['onboarded'] else 'pas encore fait'}")
    print("Clés d'API (facultatives) :")
    for name, k in st["api_keys"].items():
        print(f"  {name:<16} {'définie' if k['set'] else 'absente':<8} {k['what']}")
    b = st["browser_fetch"]
    consent = {None: "pas encore demandé (actif par défaut)", True: "accepté", False: "refusé"}[b["consent"]]
    print(f"Pages de vente (empreinte navigateur) : {consent} ; curl_cffi {'présent' if b['curl_cffi'] else 'absent'}")
    p = st["preferences"]
    caps = ", ".join(f".{t} {_money(v)}" for t, v in (p["max_price_usd"] or {}).items())
    print(f"Préférences    : extensions {', '.join('.' + t for t in p['tlds'])} ; plafonds {caps} ; "
          f"budget total {_money(p['budget_total_usd'])}")
    print(f"                 produit {p['product'] or '—'}")
    if ip:
        print(f"IP publique    : {ip} (à autoriser chez Dynadot, Tools → API)")
    return 0


def cmd_mcp(args) -> int:
    from .mcp_server import serve
    serve(http=args.http, host=args.host, port=args.port, path_token=args.path_token,
          allowed_hosts=args.allowed_host)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="wordmark-domains", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("filter", help="filtres locaux seulement, sans réseau")
    _common(p)
    p.add_argument("--words", required=True, help="CSV word,pos[,gloss], texte ou JSON")
    p.add_argument("--no-zipf", action="store_true", help="ne pas filtrer sur la fréquence")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_filter)

    p = sub.add_parser("search", help="domaines et prix de chaque mot, classement, rapport, interface")
    _common(p)
    p.add_argument("--theme", required=True)
    p.add_argument("--words", required=True, help="CSV word,pos[,gloss], texte ou JSON")
    p.add_argument("--out", help="répertoire de sortie (défaut ~/wordmark-domains-runs)")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--limit", type=int, help="ne traiter que les N premiers mots")
    p.add_argument("--top", type=int, default=20)
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--no-zipf", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--no-filter", action="store_true",
                   help="aucun filtre de mots (longueur, fréquence, nature, élogieux)")
    p.add_argument("--no-dashboard", action="store_true", help="ne pas générer dashboard.html")
    p.add_argument("--json", action="store_true", help="résumé JSON sur stdout (pour un agent)")
    p.set_defaults(func=cmd_search)

    from . import dashboard
    p = sub.add_parser("dashboard", help="interface HTML autonome pour consulter, filtrer et classer un ou plusieurs passages")
    dashboard.add_arguments(p)
    p.set_defaults(func=dashboard.main_from_args)

    p = sub.add_parser("check", help="un seul mot, résultat JSON")
    _common(p)
    p.add_argument("word")
    p.add_argument("--pos")
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("config", help="affiche la configuration effective")
    _common(p)
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("apis", help="teste les clés d'API et dit quelles sources de prix sont actives")
    p.set_defaults(func=cmd_apis)

    p = sub.add_parser("setup", help="onboarding : état, préférences, clés d'API")
    p.add_argument("action", nargs="?", default="status", choices=["status", "init", "set", "key", "done"])
    p.add_argument("values", nargs="*", help="set : clé.pointée=valeur… ; key : NOM")
    p.add_argument("--json", action="store_true", help="état en JSON (pour un agent)")
    p.add_argument("--ip", action="store_true", help="afficher aussi l'IP publique (une requête)")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("mcp", help="serveur MCP (stdio par défaut, --http pour ChatGPT)")
    p.add_argument("--http", action="store_true", help="Streamable HTTP au lieu de stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--path-token", help="secret ajouté au chemin : /<token>/mcp")
    p.add_argument("--allowed-host", action="append",
                   help="nom d'hôte public autorisé (tunnel), répétable")
    p.set_defaults(func=cmd_mcp)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
