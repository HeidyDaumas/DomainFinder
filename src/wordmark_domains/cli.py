"""The `wordmark-domains` command: brand names taken from common English words,
.com and .ai domains (free, for sale, price), ranking and dashboard. No
trademark is checked.

  wordmark-domains setup   [init|set|key|done] [--json]   onboarding: preferences, API keys, status
  wordmark-domains filter  --words words.csv             word filters only (free, no network)
  wordmark-domains search  --theme sea --words words.csv  domains and prices, ranking, report, dashboard
  wordmark-domains check   ember                         one word, JSON result
  wordmark-domains dashboard --run DIR [--run DIR…]      HTML dashboard over one or more runs
  wordmark-domains apis                                  which price sources are active
  wordmark-domains config                                effective configuration
  wordmark-domains update  [--check] [--snooze] [--json] check for a newer version, install it
  wordmark-domains mcp     [--http --port 8765]          MCP server (ChatGPT, Claude Code, Codex)

For an agent: `--json` on setup, filter and search; check always returns JSON.
API keys are read from the environment or from ~/.config/wordmark-domains/.env,
never from the project folder.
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
        over["names.filters"] = False           # no word filters (option)
    cfg = C.load(getattr(args, "config", None), **over)
    for item in getattr(args, "max_price", None) or []:
        tld, _, price = item.partition("=")
        cfg["domains"].setdefault("max_price_usd", {})[tld.strip().lstrip(".")] = float(price)
    return cfg


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help="override YAML (same keys as defaults.yaml)")
    p.add_argument("--tlds", help="priority TLDs, e.g. com,ai")
    p.add_argument("--field", help="what the product does (to drop words that describe it)")
    p.add_argument("--field-keywords", help="words that describe the product, comma-separated")
    p.add_argument("--max-price", action="append", metavar="TLD=USD",
                   help="aftermarket price cap, e.g. --max-price com=3000")
    p.add_argument("--budget-total", type=float, metavar="USD",
                   help="total budget for .com + .ai; above it, the .ai is dropped")


def cmd_filter(args) -> int:
    cfg = _cfg(args)
    ws = W.apply_filters(W.parse(args.words), cfg, use_zipf=not args.no_zipf)
    kept = W.kept(ws)
    if args.json:
        print(json.dumps([w.to_dict() for w in ws], ensure_ascii=False, indent=2))
    else:
        print(f"{len(kept)} kept / {len(ws)} received")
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
    if args.json:                          # output for an agent: nothing else on stdout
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
    print("\nNo trademark checked: have the shortlist checked before you buy.")
    print(f"{len(ranked)} words ranked, report: {out / 'report.md'}")
    if page:
        print(f"dashboard: {page}")
    for v in ranked[: args.top]:
        cells = "  ".join(f".{t}={report.dom_cell(v, t)}" for t in pri)
        print(f"{v.rank:>3}. {v.word:<12} {v.decision:<8} {cells}")
    return 0


def cmd_check(args) -> int:
    cfg = _cfg(args)
    ws = W.apply_filters(W.parse([{"word": args.word, "pos": args.pos or ""}]), cfg, use_zipf=True)
    w = ws[0]
    w.rejected = None                     # a word asked for explicitly is checked anyway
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
        print(f"\nPublic IP seen by the APIs: {ip} (allow it in Dynadot, Tools → API)")
    return 0 if all(c.status != "KO" for c in checks) else 1


def _money(x) -> str:
    return "—" if x is None else f"${float(x):,.0f}"


def cmd_setup(args) -> int:
    action, rest = args.action, args.values
    if action == "init":
        try:
            info = S.init()
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        print(f"folder: {info['home']}")
        for f in info["created"]:
            print(f"  created: {f}")
        if not info["created"]:
            print("  nothing to create, everything already exists")
        return 0
    if action == "set":
        if not rest:
            print("usage: wordmark-domains setup set dotted.key=value [...]", file=sys.stderr)
            return 2
        try:
            applied = S.set_values(rest)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        for k, v in applied.items():
            print(f"{k} = {v!r}")
        print(f"→ {S.config_path()}")
        return 0
    if action == "key":
        if len(rest) != 1:
            print("usage: wordmark-domains setup key NAME   (value typed hidden, or read from standard input)",
                  file=sys.stderr)
            return 2
        name = rest[0]
        tool = None
        if args.from_clipboard:
            # The key goes from the clipboard to the .env file: it never appears in
            # a terminal, a conversation or this command's output.
            value, tool = S.read_clipboard()
            if value is None:
                print("refused: no clipboard command found (pbpaste, wl-paste, xclip, xsel, powershell)",
                      file=sys.stderr)
                return 2
        elif sys.stdin.isatty():
            import getpass
            value = getpass.getpass(f"{name} (hidden input): ")
        else:
            value = sys.stdin.readline()
        try:
            if args.from_clipboard:
                S.check_key_shape(name, value)
            S.set_secret(name, value)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        print(f"{name} saved to {S.env_path()} (value not shown)")
        if args.from_clipboard:
            print("clipboard cleared" if S.clear_clipboard(tool) else "clipboard not cleared: clear it yourself")
        return 0
    if action == "done":
        print(f"onboarding done: {S.mark_done()}")
        return 0

    # status (default)
    ip = None
    if args.ip:
        ip = apicheck.public_ip(engine.make_net(C.load(), use_cache=False))
    st = S.status(public_ip=ip)
    if args.json:
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0
    yes = lambda b: "yes" if b else "no"  # noqa: E731
    print(f"Folder:        {st['home']}")
    print(f"  config.yaml: {yes(st['config_exists'])}   .env: {yes(st['env_exists'])}"
          + ("" if st["env_private"] is None else f" ({'private' if st['env_private'] else 'READABLE BY OTHERS: chmod 600'})"))
    print(f"Onboarding:    {'done on ' + st['onboarded_at'] if st['onboarded'] else 'not done yet'}")
    print("API keys (optional):")
    for name, k in st["api_keys"].items():
        print(f"  {name:<16} {'set' if k['set'] else 'missing':<8} {k['what']}")
    b = st["browser_fetch"]
    consent = {None: "not asked yet (on by default)", True: "accepted", False: "declined"}[b["consent"]]
    print(f"Sale pages (browser fingerprint): {consent}; curl_cffi {'installed' if b['curl_cffi'] else 'missing'}")
    p = st["preferences"]
    caps = ", ".join(f".{t} {_money(v)}" for t, v in (p["max_price_usd"] or {}).items())
    print(f"Preferences:   TLDs {', '.join('.' + t for t in p['tlds'])}; price caps {caps}; "
          f"total budget {_money(p['budget_total_usd'])}")
    print(f"               product {p['product'] or '—'}")
    if ip:
        print(f"Public IP:     {ip} (allow it in Dynadot, Tools → API)")
    return 0


def cmd_update(args) -> int:
    from . import update as U

    if args.snooze:
        info = U.snooze()
    elif args.check:
        info = U.check(force=args.force)
    else:
        info = U.apply(reinstall=not args.no_reinstall)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if info.get("status") != "error" else 1
    st = info.get("status")
    if st in ("not_git", "no_upstream"):
        print(info["message"])
        return 0
    if info.get("fetch_error") and not info.get("fetched"):
        print(f"could not reach the remote: {info['fetch_error']}")
    if "applied" in info:
        if info["applied"]:
            print(f"updated {(info.get('previous') or '')[:7]} -> {(info.get('current') or '')[:7]}"
                  + ("" if info.get("installed") in (None, True) else " (reinstall failed: run ./install.sh)"))
            for c in info.get("changes") or []:
                print(f"  {c}")
            print("Restart Claude Code or Codex to load the updated skills.")
        else:
            print(info.get("message") or f"not updated ({st})")
        return 0 if info["applied"] or info.get("message") == "already up to date" else 1
    if st == "up_to_date":
        print(f"up to date ({(info.get('current') or '')[:7]} on {info.get('upstream')})")
    else:
        word = "update available" if st == "update_available" else "update snoozed"
        print(f"{word}: {info['behind']} new commit(s) on {info.get('upstream')}")
        for c in info.get("changes") or []:
            print(f"  {c}")
        if st == "update_available":
            print("install: wordmark-domains update    not now: wordmark-domains update --snooze")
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

    p = sub.add_parser("filter", help="local filters only, no network")
    _common(p)
    p.add_argument("--words", required=True, help="CSV word,pos[,gloss], plain text or JSON")
    p.add_argument("--no-zipf", action="store_true", help="do not filter on word frequency")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_filter)

    p = sub.add_parser("search", help="domains and prices for each word, ranking, report, dashboard")
    _common(p)
    p.add_argument("--theme", required=True)
    p.add_argument("--words", required=True, help="CSV word,pos[,gloss], plain text or JSON")
    p.add_argument("--out", help="output folder (default ~/wordmark-domains-runs)")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--limit", type=int, help="only process the first N words")
    p.add_argument("--top", type=int, default=20)
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--no-zipf", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--no-filter", action="store_true",
                   help="no word filters (length, frequency, part of speech, laudatory)")
    p.add_argument("--no-dashboard", action="store_true", help="do not generate dashboard.html")
    p.add_argument("--json", action="store_true", help="JSON summary on stdout (for an agent)")
    p.set_defaults(func=cmd_search)

    from . import dashboard
    p = sub.add_parser("dashboard", help="standalone HTML dashboard to browse, filter and rank one or more runs")
    dashboard.add_arguments(p)
    p.set_defaults(func=dashboard.main_from_args)

    p = sub.add_parser("check", help="one word, JSON result")
    _common(p)
    p.add_argument("word")
    p.add_argument("--pos")
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("config", help="show the effective configuration")
    _common(p)
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("apis", help="test the API keys and show which price sources are active")
    p.set_defaults(func=cmd_apis)

    p = sub.add_parser("setup", help="onboarding: status, preferences, API keys")
    p.add_argument("action", nargs="?", default="status", choices=["status", "init", "set", "key", "done"])
    p.add_argument("values", nargs="*", help="set: dotted.key=value…; key: NAME")
    p.add_argument("--json", action="store_true", help="status as JSON (for an agent)")
    p.add_argument("--ip", action="store_true", help="also show the public IP (one request)")
    p.add_argument("--from-clipboard", action="store_true",
                   help="key: read the value from the clipboard (never printed), then clear the clipboard")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("update", help="check for a newer version of wordmark-domains and install it")
    p.add_argument("--check", action="store_true", help="only check (fetches at most once a day)")
    p.add_argument("--force", action="store_true", help="with --check: fetch now, ignore the daily limit")
    p.add_argument("--snooze", action="store_true", help="stop offering the current new version")
    p.add_argument("--no-reinstall", action="store_true", help="update the code but skip ./install.sh")
    p.add_argument("--json", action="store_true", help="JSON output (for an agent)")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("mcp", help="MCP server (stdio by default, --http for ChatGPT)")
    p.add_argument("--http", action="store_true", help="Streamable HTTP instead of stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--path-token", help="secret added to the path: /<token>/mcp")
    p.add_argument("--allowed-host", action="append",
                   help="allowed public host name (tunnel), repeatable")
    p.set_defaults(func=cmd_mcp)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
