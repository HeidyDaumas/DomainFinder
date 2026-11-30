"""Le dépôt ne contient aucune clé d'API, ni fichier .env, même ignoré par git."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "dist", "build"}
# Une vraie valeur : au moins 16 caractères après le nom de la variable.
PATTERNS = [
    re.compile(r"gd_pat_[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?:DYNADOT_API_KEY|GODADDY_PAT|PORKBUN_API_KEY|PORKBUN_SECRET_KEY|TLDSPY_API_KEY)"
               r"\s*=\s*['\"]?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?:sk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
]


def files():
    for p in ROOT.rglob("*"):
        if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS):
            yield p


def test_no_env_file_in_the_repository():
    env_files = [p.relative_to(ROOT) for p in files() if p.name == ".env" or p.name.startswith(".env.")]
    assert env_files == [], f"fichier de clés dans le dépôt : {env_files}"


def test_no_api_key_value_in_any_file():
    hits = []
    for p in files():
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hits += [f"{p.relative_to(ROOT)}: {m.group(0)[:12]}…" for pat in PATTERNS for m in pat.finditer(text)]
    assert hits == []
