#!/usr/bin/env bash
# Installe wordmark-domains pour Claude Code et Codex. Tout est réversible :
#   uv tool uninstall wordmark-domains
#   rm ~/.claude/skills/wordmark-domains ~/.agents/skills/wordmark-domains   (liens)
#
#   ./install.sh          commande + skill (Claude Code, Codex)
#   ./install.sh --mcp    en plus : serveur MCP enregistré dans Claude Code
# ChatGPT : voir docs/chatgpt.md (serveur MCP exposé en HTTPS).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$ROOT/skill/wordmark-domains"

command -v uv >/dev/null 2>&1 || { echo "uv est requis : https://docs.astral.sh/uv/" >&2; exit 1; }

echo "→ commande wordmark-domains (uv tool, mode éditable)"
uv tool install --editable "$ROOT" --force --quiet
command -v wordmark-domains >/dev/null 2>&1 \
  || echo "  ATTENTION : $(uv tool dir --bin) n'est pas dans le PATH — lancer : uv tool update-shell"

link_skill() {
  local dir="$1" label="$2" dest="$1/$3"
  mkdir -p "$dir"
  if [[ -e "$dest" && ! -L "$dest" ]]; then
    echo "  $label : $dest existe déjà et n'est pas un lien — laissé tel quel"
    return
  fi
  ln -sfn "$SKILL" "$dest"
  echo "→ skill $label : $dest"
}
link_skill "$HOME/.claude/skills" "Claude Code" "wordmark-domains"
link_skill "$HOME/.agents/skills" "Codex" "wordmark-domains"

if [[ "${1:-}" == "--mcp" ]]; then
  if command -v claude >/dev/null 2>&1; then
    claude mcp add --scope user wordmark-domains -- wordmark-domains mcp \
      && echo "→ serveur MCP enregistré dans Claude Code"
  else
    echo "  claude introuvable : serveur MCP non enregistré"
  fi
fi

cat <<MSG

Prêt. Redémarre Claude Code ou Codex pour qu'ils voient le skill, puis demande
par exemple : « trouve des noms sur le thème de la mer avec le .com et le .ai ».
Première étape : wordmark-domains setup (onboarding, clés d'API facultatives).
MSG
