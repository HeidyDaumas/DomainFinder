"""wordmark-domains MCP server.

- stdio (default): Claude Code, Codex CLI, any local MCP client.
- Streamable HTTP (`--http`): ChatGPT, which needs a public HTTPS URL.
  Expose the local port through a tunnel (see docs/chatgpt.md).

A run takes one to a few minutes, so it runs in the background.
`start_domain_search` returns an id; `get_screening` returns the progress,
then the results.
"""

from __future__ import annotations

import argparse
import threading
import traceback
import uuid
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from . import config as C
from . import engine, report
from . import words as W

INSTRUCTIONS = """\
Suggests brand names taken from common English words (nouns, verbs,
adjectives) and checks their .com and .ai domains: free at the registry, for
sale on the aftermarket, price. NO trademark is checked.
Steps: 0) setup_status on first use, 1) generate ~120 words on the theme,
2) filter_words and replace the rejected words, 3) start_domain_search,
4) get_screening every 30 s until status=done. Say clearly that trademarks
were not checked and that a trademark attorney must clear the names before
anything is bought."""

server = MCPServer(name="wordmark-domains", instructions=INSTRUCTIONS, version="0.1.0")
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)

_jobs: dict[str, dict] = {}
_lock = threading.Lock()


class WordIn(BaseModel):
    word: str = Field(description="a single English word, lowercase")
    pos: str = Field("", description="noun, verb, adjective, or several separated by commas")
    gloss: str = Field("", description="meaning of the word, in a few words")
    distinctiveness: str = Field("unknown", description="generic | descriptive | suggestive | arbitrary | unknown")
    distinctiveness_reason: str = Field("", description="short justification when distinctiveness is set")


def _cfg(field: str | None, field_keywords: list[str] | None, tlds: list[str] | None,
         max_price_usd: dict[str, float] | None, budget_total_usd: float | None = None) -> dict:
    cfg = C.load(None, **{
        "project.field": field,
        "project.field_keywords": field_keywords,
        "domains.priority": [t.lower().lstrip(".") for t in tlds] if tlds else None,
        "domains.budget_total_usd": budget_total_usd,
    })
    if max_price_usd:
        cfg["domains"]["max_price_usd"].update({k.lstrip("."): float(v) for k, v in max_price_usd.items()})
    return cfg


def _rows(run: engine.Run, top: int) -> list[dict]:
    pri = run.cfg["domains"]["priority"]
    out = []
    for v in [v for v in run.verdicts if v.rank][:top]:
        out.append({"rank": v.rank, "word": v.word, "pos": v.pos, "decision": v.decision,
                    "reason": v.reason,
                    **{f".{t}": report.dom_cell(v, t) for t in pri},
                    "priority_cost_usd": v.priority_cost})
    return out


@server.tool(annotations=READ_ONLY)
def filter_words(words: list[WordIn], field: str | None = None,
                 field_keywords: list[str] | None = None) -> dict:
    """Local filters, no network: single a-z word, length, part of speech,
    frequency of use (Zipf), laudatory adjectives, descriptiveness against the
    product. Run it before start_domain_search so you can replace the rejected
    words."""
    cfg = _cfg(field, field_keywords, None, None)
    ws = W.apply_filters(W.parse([w.model_dump() for w in words]), cfg)
    return {"kept": [w.to_dict() for w in ws if not w.rejected],
            "rejected": [{"word": w.word, "reason": w.rejected} for w in ws if w.rejected],
            "rules": {"length": cfg["names"]["length"], "zipf": cfg["names"]["zipf"],
                      "pos": cfg["names"]["pos"]}}


@server.tool(annotations=READ_ONLY)
def start_domain_search(theme: str, words: list[WordIn], tlds: list[str] | None = None,
                        max_price_usd: dict[str, float] | None = None,
                        budget_total_usd: float | None = None, field: str | None = None) -> dict:
    """Runs in the background: for each word, the priority domains (default
    .com and .ai: free at the registry, for sale on the aftermarket, price),
    a decision, and a ranking by price. NO trademark check. Call filter_words
    first to replace the rejected words. Returns a job_id to follow with
    get_screening."""
    cfg = _cfg(field, None, tlds, max_price_usd, budget_total_usd)
    return _start_job(theme, words, cfg, seconds_per_word=1.0)


def _start_job(theme: str, words: list[WordIn], cfg: dict, *, seconds_per_word: float) -> dict:
    ws = W.parse([w.model_dump() for w in words])
    job_id = uuid.uuid4().hex[:12]
    job = {"status": "running", "done": 0, "total": None, "theme": theme, "error": None,
           "run": None, "out": None}
    with _lock:
        _jobs[job_id] = job

    def progress(done: int, total: int, word: str) -> None:
        job.update(done=done, total=total, last=word)

    def work() -> None:
        try:
            run = engine.screen(ws, cfg, theme, progress=progress)
            out = report.write(run)
            job["out"] = str(out)
            page = report.write_dashboard([out], out / "dashboard.html", title=theme)
            job["dashboard"] = str(page) if page else None
            job["run"] = run
            job["status"] = "done"
        except Exception as e:  # noqa: BLE001 — reported to the client as is
            job["status"], job["error"] = "error", f"{e}\n{traceback.format_exc(limit=3)}"

    threading.Thread(target=work, daemon=True).start()
    kept = W.kept(engine.prepare_words(W.parse([w.model_dump() for w in words]), cfg))
    return {"job_id": job_id, "words_received": len(ws), "words_to_screen": len(kept),
            "trademarks_checked": False,
            "estimated_seconds": int(len(kept) * seconds_per_word) + 10}


@server.tool(annotations=READ_ONLY)
def get_screening(job_id: str, top: int = 40, include_report: bool = True) -> dict:
    """Progress of a run started by start_domain_search; once it is done, the
    ranking (top N rows) and the full Markdown report."""
    job = _jobs.get(job_id)
    if not job:
        return {"status": "unknown_job", "job_id": job_id}
    if job["status"] != "done":
        return {k: job.get(k) for k in ("status", "done", "total", "last", "error")}
    run: engine.Run = job["run"]
    res = {"status": "done", "output_dir": job["out"], "dashboard": job.get("dashboard"),
           "duration_s": run.duration_s,
           "trademarks_checked": False,
           "ranking": _rows(run, top),
           "dropped": [{"word": v.word, "reason": v.reason} for v in run.verdicts if v.decision == "DROP"],
           "pending": [{"word": v.word, "reason": v.reason} for v in run.verdicts if v.decision == "PENDING"],
           "filtered": [{"word": w.word, "reason": w.rejected} for w in run.words if w.rejected]}
    if include_report:
        res["report_markdown"] = (Path(job["out"]) / "report.md").read_text(encoding="utf-8")
    return res


@server.tool(annotations=READ_ONLY)
def setup_status() -> dict:
    """Onboarding status on the machine that runs this server: config folder,
    which API keys are set (never their value), consent to reading sale pages,
    preferences (TLDs, price caps, budget, markets). Call it before the first
    run. Keys are set on this machine (`wordmark-domains setup key NAME`),
    then the server must be restarted."""
    from . import setup as S
    return S.status()


@server.tool(annotations=READ_ONLY)
def check_update() -> dict:
    """Is a newer version of wordmark-domains available on the machine that runs
    this server? Fetches at most once a day. Installing the update is done on
    that machine (`wordmark-domains update`), then the server is restarted."""
    from . import update
    return update.check()


@server.tool(annotations=READ_ONLY)
def check_word(word: str, pos: str = "", tlds: list[str] | None = None) -> dict:
    """Immediate check of a single word (5 to 15 s): state and price of the
    priority domains, decision. No trademark is checked."""
    cfg = _cfg(None, None, tlds, None)
    w = W.apply_filters(W.parse([{"word": word, "pos": pos}]), cfg)[0]
    w.rejected = None
    net = engine.make_net(cfg)
    return engine.screen_one(w, cfg, engine.Domains(net, cfg)).to_dict()


def serve(http: bool = False, host: str = "127.0.0.1", port: int = 8765,
          path_token: str | None = None, allowed_hosts: list[str] | None = None) -> None:
    if not http:
        server.run("stdio")
        return
    from mcp.server.transport_security import TransportSecuritySettings

    security = None
    if allowed_hosts:
        if "*" in allowed_hosts:
            security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
        else:
            hosts = [h for a in allowed_hosts for h in (a, f"{a}:*")]
            security = TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=["127.0.0.1:*", "localhost:*", *hosts],
                allowed_origins=["https://chatgpt.com", "https://chat.openai.com",
                                 *[f"https://{a}" for a in allowed_hosts]])
    path = f"/{path_token.strip('/')}/mcp" if path_token else "/mcp"
    print(f"wordmark-domains MCP: http://{host}:{port}{path}", flush=True)
    server.run("streamable-http", host=host, port=port, streamable_http_path=path,
               transport_security=security)


def main() -> None:
    ap = argparse.ArgumentParser(prog="wordmark-domains-mcp")
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--path-token")
    ap.add_argument("--allowed-host", action="append")
    a = ap.parse_args()
    serve(http=a.http, host=a.host, port=a.port, path_token=a.path_token, allowed_hosts=a.allowed_host)


if __name__ == "__main__":
    main()
