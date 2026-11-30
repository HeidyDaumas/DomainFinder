"""Onboarding: user folder, preferences, API keys, configuration status.

Everything lives in one folder, read by the command and by the MCP server:

  ~/.config/wordmark-domains/config.yaml   preferences, merged after the defaults
  ~/.config/wordmark-domains/.env          API keys (chmod 600), loaded without overriding the environment

`WORDMARK_DOMAINS_HOME` (or `XDG_CONFIG_HOME`) moves this folder, but never
into a git repository: the tool refuses to write a key there, even if git
would ignore the file.
Keys are never shown: the status only says "set" or "missing".
"""

from __future__ import annotations

import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import __version__, env

# Optional API keys: what each one adds, in one line.
API_KEYS = {
    "DYNADOT_API_KEY": "Dynadot: exact registry prices (premium included) for free domains",
    "GODADDY_PAT": 'GoDaddy: official confirmation of domains for sale, Afternic "buy now" prices',
}

CONFIG_HEADER = (
    "# wordmark-domains preferences, merged after the package defaults.\n"
    "# Edit by hand or with: wordmark-domains setup set dotted.key=value\n"
)
ENV_TEMPLATE = (
    "# wordmark-domains API keys, all optional. One NAME=value line per key.\n"
    "# Only you can read this file (chmod 600). Do not share it, do not commit it.\n"
    "# Fill it with: wordmark-domains setup key NAME   (hidden input)\n"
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


# ------------------------------------------------------------------ reading
def load_user_config() -> dict:
    p = config_path()
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def load_user_env() -> list[str]:
    p = env_path()
    return env.load(p) if p.exists() else []


# ------------------------------------------------------------------ writing
def inside_git_repo(path: Path) -> Path | None:
    """Root of the git repository that would contain `path`, or None."""
    p = path.expanduser().resolve()
    for parent in (p, *p.parents):
        if (parent / ".git").exists():
            return parent
    return None


def _refuse_repo(path: Path) -> None:
    if repo := inside_git_repo(path):
        raise ValueError(f"{path} is inside the git repository {repo}. API keys live outside "
                         "any repository (default ~/.config/wordmark-domains), even if git ignores them.")


def init() -> dict:
    """Create the folder and both files if they are missing. Never overwrite anything."""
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
    """`dotted.key=value`; the value is parsed as YAML (20000, false, [com, ai]).
    Refuse UPPERCASE names: those are API keys, and they go in .env."""
    data = load_user_config()
    applied = {}
    for pair in pairs:
        key, sep, raw = pair.partition("=")
        key = key.strip()
        if not sep or not key:
            raise ValueError(f"expected key=value: {pair!r}")
        if _SECRET_NAME.fullmatch(key):
            raise ValueError(f"{key} looks like an API key: use `wordmark-domains setup key {key}`")
        value = yaml.safe_load(raw) if raw.strip() else None
        node = data
        *parents, leaf = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise ValueError(f"{key}: {part} is not a section")
        node[leaf] = value
        applied[key] = value
    _write_config(data)
    return applied


def set_secret(name: str, value: str) -> None:
    """Write NAME=value to .env (replaces the existing or commented-out line)."""
    if not _SECRET_NAME.fullmatch(name):
        raise ValueError(f"invalid variable name: {name!r}")
    value = value.strip()
    if not value or "\n" in value:
        raise ValueError("empty or multi-line value")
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


# Commands that read / clear the system clipboard, tried in order.
_CLIPBOARD_READ = [["pbpaste"], ["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"],
                   ["xsel", "--clipboard", "--output"], ["powershell", "-NoProfile", "-Command", "Get-Clipboard"]]
_CLIPBOARD_CLEAR = {"pbpaste": (["pbcopy"], ""), "wl-paste": (["wl-copy", "--clear"], None),
                    "xclip": (["xclip", "-selection", "clipboard", "-i"], ""),
                    "xsel": (["xsel", "--clipboard", "--clear"], None),
                    "powershell": (["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $null"], None)}
# Known shapes, so that whatever happens to be in the clipboard is not saved as a key.
KEY_PREFIXES = {"GODADDY_PAT": "gd_pat_"}


def read_clipboard() -> tuple[str | None, str | None]:
    """(clipboard text, command used). (None, None) when no clipboard command works."""
    import shutil
    import subprocess

    for cmd in _CLIPBOARD_READ:
        if shutil.which(cmd[0]) is None:
            continue
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        return out, cmd[0]
    return None, None


def clear_clipboard(tool: str | None) -> bool:
    import subprocess

    spec = _CLIPBOARD_CLEAR.get(tool or "")
    if not spec:
        return False
    cmd, stdin = spec
    try:
        subprocess.run(cmd, input=stdin, text=True, capture_output=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def check_key_shape(name: str, value: str) -> None:
    """Refuses clipboard content that cannot be the key: several lines, spaces,
    too short or too long, or the wrong prefix for a known key."""
    v = value.strip()
    if not v or "\n" in v or " " in v or not 8 <= len(v) <= 512:
        raise ValueError("the clipboard does not hold a single key (empty, several lines, spaces or odd length)")
    prefix = KEY_PREFIXES.get(name)
    if prefix and not v.startswith(prefix):
        raise ValueError(f"the clipboard does not look like a {name} (it should start with {prefix})")


def mark_done() -> str:
    data = load_user_config()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data.setdefault("onboarding", {}).update(completed_at=stamp, version=__version__)
    _write_config(data)
    return stamp


# ------------------------------------------------------------------- status
def _env_private() -> bool | None:
    p = env_path()
    if not p.exists():
        return None
    return not (p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))


def status(*, public_ip: str | None = None) -> dict:
    """Onboarding status, without any secret value."""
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
