"""Résultat « marques » minimal.

La version lite ne vérifie aucune marque : chaque mot porte un verdict
`NON_VERIFIE`. Le format de results.json reste celui de la version complète
(wordmark-domains), pour que l'interface et les autres outils le lisent tels quels.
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
