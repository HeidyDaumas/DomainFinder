"""Update check and install, for a tool installed from a git clone of this repository.

`check()` compares the local checkout with its upstream branch. It fetches at
most once per `interval_hours` (default 24) unless forced, so a skill can run
it on every start without slowing anything down. A failed fetch (offline, no
credentials) is reported, never raised: the check must never block the user.

`apply()` fast-forwards the checkout (`git pull --ff-only`) and reinstalls the
tool with `install.sh`. It refuses when the checkout has local changes or
local commits, rather than merging or overwriting anything.

State (last fetch, snoozed version) lives in ~/.config/wordmark-domains/update.json,
next to the other user settings, never in the repository.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

DEFAULT_INTERVAL_HOURS = 24


def repo_root() -> Path | None:
    """Root of the git checkout the tool runs from, or None (wheel install).
    `WORDMARK_DOMAINS_REPO` points elsewhere (tests, unusual installs)."""
    if custom := os.environ.get("WORDMARK_DOMAINS_REPO"):
        root = Path(custom).expanduser()
    else:
        root = Path(__file__).resolve().parents[2]      # src/wordmark_domains/update.py -> repo
    return root if (root / ".git").exists() else None


def _git(root: Path, *args: str, timeout: float = 20) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")     # never hang on a credential prompt
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          timeout=timeout, env=env)


def _out(root: Path, *args: str) -> str | None:
    try:
        r = _git(root, *args)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _state_path() -> Path:
    from . import setup
    return setup.home() / "update.json"


def _load_state() -> dict:
    p = _state_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    from . import setup
    p = _state_path()
    setup._refuse_repo(p.parent)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2), encoding="utf-8")


def check(*, force: bool = False, fetch: bool = True, interval_hours: float | None = None) -> dict:
    """Status of the checkout against its upstream. Keys:
    status: up_to_date | update_available | snoozed | not_git | no_upstream | error
    plus repo, branch, upstream, current, latest, behind, ahead, dirty, changes,
    fetched, fetch_error, last_fetch."""
    root = repo_root()
    if root is None:
        return {"status": "not_git", "message": "not installed from a git clone: reinstall with ./install.sh "
                                                "from a clone to get update checks"}
    branch = _out(root, "rev-parse", "--abbrev-ref", "HEAD")
    upstream = _out(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    base = {"repo": str(root), "branch": branch, "upstream": upstream}
    if not upstream:
        return {**base, "status": "no_upstream", "message": "the branch has no upstream to compare with"}

    state = _load_state()
    hours = DEFAULT_INTERVAL_HOURS if interval_hours is None else interval_hours
    fetched, fetch_error = False, None
    if fetch and (force or time.time() - float(state.get("last_fetch", 0)) > hours * 3600):
        try:
            r = _git(root, "fetch", "--quiet")
            if r.returncode == 0:
                fetched = True
                state["last_fetch"] = time.time()
                _save_state(state)
            else:
                fetch_error = (r.stderr.strip() or f"git fetch exited {r.returncode}")[:300]
        except (OSError, subprocess.SubprocessError) as e:
            fetch_error = f"{type(e).__name__}: {e}"[:300]

    current = _out(root, "rev-parse", "HEAD")
    latest = _out(root, "rev-parse", "@{u}")
    behind = int(_out(root, "rev-list", "--count", "HEAD..@{u}") or 0)
    ahead = int(_out(root, "rev-list", "--count", "@{u}..HEAD") or 0)
    dirty = bool(_out(root, "status", "--porcelain", "--untracked-files=no"))
    log = _out(root, "log", "--format=%h %s", "-n", "20", "HEAD..@{u}") or ""
    snoozed = bool(behind) and state.get("snoozed") == latest
    status = "update_available" if behind and not snoozed else "snoozed" if behind else "up_to_date"
    if fetch_error and not fetched and status == "up_to_date" and not state.get("last_fetch"):
        status = "error"                                  # never managed to reach the remote
    return {**base, "status": status, "current": current, "latest": latest, "behind": behind,
            "ahead": ahead, "dirty": dirty, "changes": [line for line in log.splitlines() if line],
            "fetched": fetched, "fetch_error": fetch_error, "last_fetch": state.get("last_fetch")}


def snooze() -> dict:
    """Stop offering the current latest version; a newer one is offered again."""
    info = check(fetch=False)
    if info.get("latest"):
        state = _load_state()
        state["snoozed"] = info["latest"]
        _save_state(state)
    return check(fetch=False)


def apply(*, reinstall: bool = True) -> dict:
    """Fast-forward to the upstream version, then reinstall. Refuses local changes."""
    info = check(force=True)
    if info["status"] in ("not_git", "no_upstream", "error"):
        return {**info, "applied": False}
    if not info["behind"]:
        return {**info, "applied": False, "message": "already up to date"}
    if info["dirty"]:
        return {**info, "applied": False, "message": "the checkout has local changes: commit or stash them first"}
    if info["ahead"]:
        return {**info, "applied": False, "message": "the checkout has local commits not on the upstream: "
                                                      "update it by hand (git pull --rebase)"}
    root = Path(info["repo"])
    r = _git(root, "pull", "--ff-only", "--quiet", timeout=60)
    if r.returncode != 0:
        return {**info, "applied": False, "message": f"git pull failed: {r.stderr.strip()[:300]}"}
    installed, install_output = None, None
    if reinstall and (root / "install.sh").exists():
        p = subprocess.run(["bash", str(root / "install.sh")], capture_output=True, text=True, timeout=600)
        installed = p.returncode == 0
        install_output = (p.stdout + p.stderr)[-1500:]
    state = _load_state()
    state.pop("snoozed", None)
    _save_state(state)
    after = check(fetch=False)
    return {**after, "applied": True, "previous": info["current"], "installed": installed,
            "install_output": install_output, "changes": info["changes"]}
