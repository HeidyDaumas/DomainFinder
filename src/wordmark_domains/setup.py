"""Onboarding : dossier utilisateur, préférences, clés d'API, état de la configuration.

Tout vit dans un seul dossier, lu par la commande comme par le serveur MCP :

  ~/.config/wordmark-domains/config.yaml   préférences, fusionnées après les défauts
  ~/.config/wordmark-domains/.env          clés d'API (chmod 600), chargées sans écraser l'environnement

`WORDMARK_DOMAINS_HOME` (ou `XDG_CONFIG_HOME`) déplace ce dossier, mais jamais
dans un dépôt git : l'outil refuse d'y écrire une clé, même si le fichier
serait ignoré par git.
Les clés ne sont jamais affichées : l'état dit seulement « définie » ou « absente ».
"""

from __future__ import annotations

import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import __version__, env

# Clés d'API facultatives : ce qu'elles apportent, en une ligne.
API_KEYS = {
    "DYNADOT_API_KEY": "Dynadot : prix registre exacts (premium compris) des domaines libres",
    "GODADDY_PAT": "GoDaddy : confirmation officielle des ventes, prix « acheter maintenant » Afternic",
}

CONFIG_HEADER = (
    "# Préférences de wordmark-domains, fusionnées après les défauts du paquet.\n"
    "# Modifier à la main ou avec : wordmark-domains setup set clé.pointée=valeur\n"
)
ENV_TEMPLATE = (
    "# Clés d'API de wordmark-domains, toutes facultatives. Une ligne NOM=valeur.\n"
    "# Fichier lisible par toi seul (chmod 600). Ne le partage pas, ne le commite pas.\n"
    "# Remplir avec : wordmark-domains setup key NOM   (saisie masquée)\n"
    + "".join(f"# {name}=\n" for name in API_KEYS)
)
_SECRET_NAME = re.compile(r"[A-Z][A-Z0-9_]*")


def home() -> Path:
    if custom := os.environ.get("WORDMARK_DOMAINS_HOME"):
        return Path(custom).expanduser()
    return Path(os.environ.get("XDG_CONFIG_HOME") or "~/.config").expanduser() / "wordmark-domains"


def config_path() -> Path:
    return home() / "config.yaml"


def env_path() -> Path:
    return home() / ".env"


# ------------------------------------------------------------------ lecture
def load_user_config() -> dict:
    p = config_path()
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def load_user_env() -> list[str]:
    p = env_path()
    return env.load(p) if p.exists() else []


# ----------------------------------------------------------------- écriture
def inside_git_repo(path: Path) -> Path | None:
    """Racine du dépôt git qui contiendrait `path`, ou None."""
    p = path.expanduser().resolve()
    for parent in (p, *p.parents):
        if (parent / ".git").exists():
            return parent
    return None


def _refuse_repo(path: Path) -> None:
    if repo := inside_git_repo(path):
        raise ValueError(f"refusé : {path} est dans le dépôt git {repo}. Les clés d'API vivent hors de "
                         "tout dépôt (défaut ~/.config/wordmark-domains), même ignorées par git.")


def init() -> dict:
    """Crée le dossier et les deux fichiers s'ils manquent. N'écrase jamais rien."""
    d = home()
    _refuse_repo(d)
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    created = []
    if not config_path().exists():
        config_path().write_text(CONFIG_HEADER, encoding="utf-8")
        created.append(str(config_path()))
    if not env_path().exists():
        env_path().write_text(ENV_TEMPLATE, encoding="utf-8")
        created.append(str(env_path()))
    os.chmod(env_path(), 0o600)
    return {"home": str(d), "created": created}


def _write_config(data: dict) -> None:
    init()
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False) if data else ""
    config_path().write_text(CONFIG_HEADER + body, encoding="utf-8")


def set_values(pairs: list[str]) -> dict:
    """`clé.pointée=valeur` ; la valeur est lue en YAML (20000, false, [com, ai]).
    Refuse les noms en MAJUSCULES : ce sont des clés d'API, elles vont dans .env."""
    data = load_user_config()
    applied = {}
    for pair in pairs:
        key, sep, raw = pair.partition("=")
        key = key.strip()
        if not sep or not key:
            raise ValueError(f"attendu clé=valeur : {pair!r}")
        if _SECRET_NAME.fullmatch(key):
            raise ValueError(f"{key} ressemble à une clé d'API : utiliser `wordmark-domains setup key {key}`")
        value = yaml.safe_load(raw) if raw.strip() else None
        node = data
        *parents, leaf = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise ValueError(f"{key} : {part} n'est pas une section")
        node[leaf] = value
        applied[key] = value
    _write_config(data)
    return applied


def set_secret(name: str, value: str) -> None:
    """Écrit NOM=valeur dans .env (remplace la ligne existante ou commentée)."""
    if not _SECRET_NAME.fullmatch(name):
        raise ValueError(f"nom de variable invalide : {name!r}")
    value = value.strip()
    if not value or "\n" in value:
        raise ValueError("valeur vide ou sur plusieurs lignes")
    init()
    lines = env_path().read_text(encoding="utf-8").splitlines()
    pattern = re.compile(rf"^\s*#?\s*(?:export\s+)?{re.escape(name)}\s*=")
    for i, line in enumerate(lines):
        if pattern.match(line):
            lines[i] = f"{name}={value}"
            break
    else:
        lines.append(f"{name}={value}")
    env_path().write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(env_path(), 0o600)
    os.environ[name] = value


def mark_done() -> str:
    data = load_user_config()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data.setdefault("onboarding", {}).update(completed_at=stamp, version=__version__)
    _write_config(data)
    return stamp


# -------------------------------------------------------------------- état
def _env_private() -> bool | None:
    p = env_path()
    if not p.exists():
        return None
    return not (p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))


def status(*, public_ip: str | None = None) -> dict:
    """État de l'onboarding, sans aucune valeur secrète."""
    from . import config as C

    load_user_env()
    cfg = C.load()
    user = load_user_config()
    dom = cfg["domains"]
    browser = ((user.get("domains") or {}).get("aftermarket") or {}).get("browser_fetch")
    try:
        import curl_cffi  # noqa: F401
        curl = True
    except ImportError:
        curl = False
    onboarding = user.get("onboarding") or {}
    return {
        "version": __version__,
        "home": str(home()),
        "config_file": str(config_path()), "config_exists": config_path().exists(),
        "env_file": str(env_path()), "env_exists": env_path().exists(), "env_private": _env_private(),
        "onboarded": bool(onboarding.get("completed_at")),
        "onboarded_at": onboarding.get("completed_at"),
        "api_keys": {name: {"set": bool(os.environ.get(name)), "what": what} for name, what in API_KEYS.items()},
        "browser_fetch": {"consent": browser, "effective": browser is not False and curl, "curl_cffi": curl},
        "preferences": {
            "tlds": dom.get("priority"),
            "max_price_usd": dom.get("max_price_usd"),
            "budget_total_usd": dom.get("budget_total_usd"),
            "product": (cfg.get("project") or {}).get("field") or None,
        },
        "public_ip": public_ip,
    }
