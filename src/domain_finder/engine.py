"""Orchestration: word filters → domains → decision → ranking.

Lite version: no trademark is checked. Each word carries the trademark
verdict `NON_VERIFIE`; only the priority domains and their prices decide.
`names.filters: false` (option `--no-filter`) turns the word filters off:
every word received is then checked, except words that cannot be written as
a domain name, and duplicates.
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
    """No trademark request: the verdict says "not checked" explicitly."""
    return TmResult(word=word, verdict="NON_VERIFIE")


def filters_enabled(cfg: dict) -> bool:
    return bool((cfg.get("names") or {}).get("filters", True))


_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def technical_only(word_list: list[W.Word]) -> list[W.Word]:
    """Without word filters: only remove what cannot be a domain name
    (characters other than a-z, 0-9 and hyphen) and duplicates. The Zipf
    frequency is computed for information, never to drop a word."""
    from wordfreq import zipf_frequency

    seen: set[str] = set()
    for w in word_list:
        w.word = (w.word or "").strip().lower()
        w.rejected = None
        if not _LABEL.fullmatch(w.word):
            w.rejected = "not usable as a domain name (characters)"
        elif w.word in seen:
            w.rejected = "duplicate"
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
    doms.grid()                         # price list and RDAP bootstrap: once, before the threads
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
