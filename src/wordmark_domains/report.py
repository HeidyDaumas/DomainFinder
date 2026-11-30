"""Outputs of a run: report.md, ranking.csv, words.csv, results.json."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from .decide import Verdict
from .engine import Run


STATE_LABEL = {"REGISTRABLE": "free", "EN_VENTE": "for sale", "PRIS": "taken",
               "INCONNU": "unknown", "NON_VERIFIE": "—"}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "theme"


def output_dir(run: Run, base: str | Path | None = None) -> Path:
    base = Path(base or run.cfg.get("output", {}).get("dir", "~/wordmark-domains-runs")).expanduser()
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return base / f"{slugify(run.theme)}-{stamp}"


def money(x: float | None) -> str:
    return "?" if x is None else f"${x:,.0f}"


def dom_cell(v: Verdict, tld: str) -> str:
    s = v.domains.get(tld)
    if s is None:
        return ""
    label = STATE_LABEL.get(s.state, s.state)
    if s.state == "REGISTRABLE":
        return f"free · {money(s.cost)}"
    if s.state == "EN_VENTE":
        venue = f" ({s.venue})" if s.venue else ""
        if s.price_kind == "floor":
            return f"for sale{venue} · floor {money(s.cost)} ✗"
        return f"for sale{venue} · {money(s.cost)}" + ("" if s.acquirable else " ✗")
    return label


LITE_DISCLAIMER = (
    "> **No trademark was checked.** A free domain says nothing about trademarks: a name "
    "whose domains are free may already be registered as a trademark. Before you buy, "
    "have a trademark attorney check the shortlist (INPI, EUIPO and USPTO databases). "
    'Nothing here says that a name is "legally available".'
)


def is_lite(run: Run) -> bool:
    """Always true in wordmark-domains: no trademark is checked."""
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

    title = f'# Domains for "{run.theme}" — {run.started_at[:10]}'
    markets_line = "- Trademarks: **not checked** (wordmark-domains does not check trademarks)"
    sources = "DNS + RDAP (domains), home pages (for-sale signals), Porkbun price list (registry prices)"
    legend = ""
    lines = [title, "", LITE_DISCLAIMER, "",
             "## Parameters", "",
             markets_line,
             f"- Priority TLDs: {', '.join('.' + t for t in pri)} — aftermarket price cap: "
             + ", ".join(f".{t} {money(caps.get(t))}" for t in pri),
             f"- Product (descriptiveness test): {cfg.get('project', {}).get('field') or 'not specified'}",
             f"- Words: {len(run.words)} received, {len(kept)} screened, {len(rejected)} filtered out"
             + ("" if (cfg.get("names") or {}).get("filters", True) else
                " (word filters off: only invalid characters and duplicates are dropped)"),
             f"- Sources: {sources}",
             f"- {run.net_calls} network requests, {run.cache_hits} cache hits, {run.duration_s} s",
             "", legend +
             '"✗": for sale, but the price is unknown, above the cap, or only a floor '
             "(the seller's minimum offer on a \"make an offer\" lander, never a purchase price).", "",
             "## Ranking", ""]
    if ranked:
        head = ["#", "Word", "Part of speech", "Decision"] + \
               [f".{t}" for t in pri] + ["Priority cost", "Reason"]
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for v in ranked:
            row = [str(v.rank), f"**{v.word}**", v.pos, v.decision] + \
                  [dom_cell(v, t) for t in pri] + [money(v.priority_cost), v.reason]
            lines.append("| " + " | ".join(row) + " |")
    else:
        lines.append("No word ranked GO, GO_COND or WATCH.")

    lines += ["", "## Dropped", ""]
    lines += [f"- **{v.word}** — {v.reason}" for v in drops] or ["None."]
    if pending:
        lines += ["", "## Pending (incomplete data, run again later)", ""]
        lines += [f"- **{v.word}** — {v.reason}" for v in pending]
    lines += ["", "## Filtered out before screening (no request spent)", ""]
    lines += [f"- {w.word} — {w.rejected}" for w in rejected] or ["None."]
    tm_bullets = ["- **Trademarks**: **not checked**. Have a trademark attorney check the shortlist "
                  "(INPI, EUIPO, tmsearch.uspto.gov) before you buy a domain."]
    lines += ["", "## Check before you invest", "", *tm_bullets,
              "- **Domains for sale**: a listed price is not guaranteed. Use an escrow service "
              "and check the owner in RDAP.",
              "- **Free domains**: standard registry price; a premium price is still possible "
              "(check with the registrar). A .ai domain is registered for two years minimum.",
              "- **Descriptiveness**: "
              + ("estimated by AI or by a heuristic; get it confirmed."
                 if cfg.get("project", {}).get("field") else
                 "not tested (no product given); only laudatory adjectives are flagged."),
              "", f"Files: `{out}`"]
    return "\n".join(lines) + "\n"


def write_dashboard(runs: list[str | Path], out: str | Path, **kw) -> Path | None:
    """Standalone HTML dashboard (dashboard module, one page, no server).
    None if this version of the package does not ship the module yet."""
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
