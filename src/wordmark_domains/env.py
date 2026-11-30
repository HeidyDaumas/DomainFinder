"""Chargement d'un fichier .env (KEY=VALUE) dans os.environ, sans écraser ce
qui est déjà défini. Pas de dépendance : le format est trivial."""

from __future__ import annotations

import os
import re
from pathlib import Path

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def load(path: str | Path) -> list[str]:
    """Renvoie les noms des variables effectivement ajoutées."""
    added = []
    for raw in Path(path).expanduser().read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = _LINE.match(raw)
        if not m:
            continue
        key, value = m.group(1), m.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if not value or key in os.environ:
            continue
        os.environ[key] = value
        added.append(key)
    return added
