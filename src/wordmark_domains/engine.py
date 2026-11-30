"""Orchestration : filtres de mots → domaines → décision → classement.

Version lite : aucune marque n'est vérifiée. Chaque mot porte un verdict
marques `NON_VERIFIE` ; seuls les domaines prioritaires et leurs prix
décident. `names.filters: false` (option `--no-filter`) désactive les filtres
de mots : tout mot reçu est alors vérifié, sauf ceux qu'on ne peut pas écrire
comme nom de domaine, et les doublons.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from . import words as W
from .decide import Verdict, decide, rank
from .domains import Domains
from .net import Net
from .models import TmResult

Progress = Callable[[int, int, str], None]


@dataclass
class Run:
    theme: str
    started_at: str
    cfg: dict
    words: list[W.Word]
    verdicts: list[Verdict] = field(default_factory=list)
    duration_s: float = 0.0
    net_calls: int = 0
    cache_hits: int = 0


def make_net(cfg: dict, *, use_cache: bool = True) -> Net:
    c = cfg.get("cache") or {}
    return Net(cache_dir=c.get("dir") if use_cache else None, ttl_days=c.get("ttl_days", 7))


def not_checked(word: str) -> TmResult:
    """Aucune requête de marque : verdict explicitement « non vérifié »."""
    return TmResult(word=word, verdict="NON_VERIFIE")


def filters_enabled(cfg: dict) -> bool:
    return bool((cfg.get("names") or {}).get("filters", True))


_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def technical_only(word_list: list[W.Word]) -> list[W.Word]:
    """Sans filtres de mots : on ne retire que ce qui ne peut pas être un nom de
    domaine (caractères hors a-z, 0-9, tiret) et les doublons. La fréquence
    Zipf est calculée pour information, jamais pour écarter."""
    from wordfreq import zipf_frequency

    seen: set[str] = set()
    for w in word_list:
        w.word = (w.word or "").strip().lower()
        w.rejected = None
        if not _LABEL.fullmatch(w.word):
            w.rejected = "pas utilisable comme nom de domaine (caractères)"
        elif w.word in seen:
            w.rejected = "doublon"
        else:
            seen.add(w.word)
            w.zipf = round(zipf_frequency(w.word, "en"), 2)
    return word_list


def prepare_words(word_list: list[W.Word], cfg: dict, *, use_zipf: bool = True) -> list[W.Word]:
    if filters_enabled(cfg):
        return W.apply_filters(word_list, cfg, use_zipf=use_zipf)
    return technical_only(word_list)


def screen_one(word: W.Word, cfg: dict, doms: Domains) -> Verdict:
    results = {tld: doms.check(f"{word.word}.{tld}") for tld in cfg["domains"]["priority"]}
    return decide(word, not_checked(word.word), results, cfg)


def screen(word_list: list[W.Word], cfg: dict, theme: str = "", *, net: Net | None = None,
           workers: int = 4, progress: Progress | None = None, use_zipf: bool = True) -> Run:
    started = time.monotonic()
    net = net or make_net(cfg)
    run = Run(theme=theme, started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
              cfg=cfg, words=prepare_words(word_list, cfg, use_zipf=use_zipf))
    todo = W.kept(run.words)
    doms = Domains(net, cfg)
    doms.grid()                         # grille de prix et bootstrap RDAP : une fois, avant les threads
    doms.rdap_base("com")

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(screen_one, w, cfg, doms): w for w in todo}
        for done, fut in enumerate(as_completed(futures), start=1):
            run.verdicts.append(fut.result())
            if progress:
                progress(done, len(todo), futures[fut].word)

    run.verdicts = rank(run.verdicts, cfg)
    run.duration_s = round(time.monotonic() - started, 1)
    run.net_calls, run.cache_hits = net.calls, net.cache_hits
    return run
