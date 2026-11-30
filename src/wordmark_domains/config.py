"""Chargement de la configuration, dans cet ordre (le dernier gagne) :
défauts du paquet → préférences de l'onboarding (~/.config/wordmark-domains/config.yaml)
→ fichier --config → options de la ligne de commande. Les clés d'API du
dossier utilisateur (.env) sont chargées au passage, sans écraser l'environnement."""

from __future__ import annotations

import copy
from importlib import resources
from pathlib import Path
from typing import Any

import yaml


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def defaults() -> dict:
    text = resources.files("wordmark_domains").joinpath("defaults.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def _normalize(raw: dict) -> dict:
    """Noms de clés de classement acceptés sous leur ancienne forme."""
    ranking = raw.get("ranking") or {}
    if "order" in ranking:
        alias = {"final_score": "tiebreak_score", "en_common_noun": "en_common_word"}
        ranking["order"] = [alias.get(k, k) for k in ranking["order"]]
    return raw


def load(path: str | Path | None = None, **overrides: Any) -> dict:
    """Configuration effective. `overrides` : clés pointées, ex. {"domains.priority": ["com"]}."""
    from . import setup

    setup.load_user_env()
    cfg = _deep_merge(defaults(), _normalize(setup.load_user_config()))
    cfg.setdefault("project", {"field": "", "field_keywords": []})
    if path:
        raw = yaml.safe_load(Path(path).expanduser().read_text(encoding="utf-8")) or {}
        cfg = _deep_merge(cfg, _normalize(raw))
    for dotted, value in overrides.items():
        if value is None:
            continue
        node = cfg
        *parents, leaf = dotted.split(".")
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    return cfg
