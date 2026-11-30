"""Serveur MCP de wordmark-domains.

- stdio (défaut) : Claude Code, Codex CLI, tout client MCP local.
- Streamable HTTP (`--http`) : ChatGPT, qui exige une URL HTTPS publique —
  exposer le port local par un tunnel (voir docs/chatgpt.md).

Un passage prend une à quelques minutes : il tourne en tâche de fond.
`start_domain_search` rend un identifiant, `get_screening` rend l'avancement
puis les résultats.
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
Propose des noms de marque tirés de mots anglais courants (noms, verbes,
adjectifs) et vérifie leurs domaines .com et .ai : libre au registre, en vente
sur le marché secondaire, prix. AUCUNE marque n'est vérifiée.
Déroulé : 0) setup_status à la première utilisation, 1) générer ~120 mots sur
le thème, 2) filter_words et remplacer les mots rejetés, 3) start_domain_search,
4) get_screening toutes les 30 s jusqu'à status=done. Dire clairement que les
marques n'ont pas été vérifiées et qu'un conseil doit valider avant achat."""

server = MCPServer(name="wordmark-domains", instructions=INSTRUCTIONS, version="0.1.0")
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)

_jobs: dict[str, dict] = {}
_lock = threading.Lock()


class WordIn(BaseModel):
    word: str = Field(description="un seul mot anglais, en minuscules")
    pos: str = Field("", description="noun, verb, adjective, ou plusieurs séparés par des virgules")
    gloss: str = Field("", description="sens du mot en quelques mots")
    distinctiveness: str = Field("unknown", description="generic | descriptive | suggestive | arbitrary | unknown")
    distinctiveness_reason: str = Field("", description="justification courte si distinctiveness est renseignée")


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
    """Filtres locaux, sans réseau : mot simple a-z, longueur, nature
    grammaticale, fréquence d'usage (Zipf), adjectifs élogieux, descriptivité
    par rapport au produit. À lancer avant start_domain_search pour remplacer les
    mots rejetés."""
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
    """En tâche de fond : pour chaque mot, domaines prioritaires (défaut .com
    et .ai : libre au registre, en vente sur le marché secondaire, prix),
    décision et classement par prix. AUCUNE vérification de marque. Appeler
    filter_words avant pour remplacer les mots rejetés. Rend un job_id à
    suivre avec get_screening."""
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
        except Exception as e:  # noqa: BLE001 — rapporté au client tel quel
            job["status"], job["error"] = "error", f"{e}\n{traceback.format_exc(limit=3)}"

    threading.Thread(target=work, daemon=True).start()
    kept = W.kept(engine.prepare_words(W.parse([w.model_dump() for w in words]), cfg))
    return {"job_id": job_id, "words_received": len(ws), "words_to_screen": len(kept),
            "trademarks_checked": False,
            "estimated_seconds": int(len(kept) * seconds_per_word) + 10}


@server.tool(annotations=READ_ONLY)
def get_screening(job_id: str, top: int = 40, include_report: bool = True) -> dict:
    """Avancement d'un passage lancé par start_domain_search ; une fois terminé,
    le classement (top N lignes) et le rapport complet en Markdown."""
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
    """État de l'onboarding sur la machine qui fait tourner ce serveur : dossier
    de configuration, clés d'API présentes ou non (jamais leur valeur),
    consentement à la lecture des pages de vente, préférences (extensions,
    plafonds, budget, marchés). À appeler avant le premier passage. Les clés se
    règlent sur cette machine (`wordmark-domains setup key NOM`), puis
    redémarrer le serveur."""
    from . import setup as S
    return S.status()


@server.tool(annotations=READ_ONLY)
def check_word(word: str, pos: str = "", tlds: list[str] | None = None) -> dict:
    """Vérification immédiate d'un seul mot (5 à 15 s) : état et prix des
    domaines prioritaires, décision. Aucune marque vérifiée."""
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
    print(f"wordmark-domains MCP : http://{host}:{port}{path}", flush=True)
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
