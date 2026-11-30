"""Minimal "trademarks" result.

The lite version checks no trademark: each word carries the verdict
`NON_VERIFIE`. results.json keeps the format of the full version
(wordmark-domains), so the dashboard and other tools can read it as is.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TmResult:
    word: str
    verdict: str = "NON_VERIFIE"
    markets: dict[str, str] = field(default_factory=dict)
    conflicts: list = field(default_factory=list)
    risk_count: int = 0
    error: str | None = None
