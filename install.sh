#!/usr/bin/env bash
# Installs wordmark-domains for Claude Code and Codex. Everything can be undone:
#   uv tool uninstall wordmark-domains
#   rm ~/.claude/skills/wordmark-domains ~/.agents/skills/wordmark-domains   (links)
#
#   ./install.sh          command + skill (Claude Code, Codex)
#   ./install.sh --mcp    also registers the MCP server in Claude Code
# ChatGPT: see docs/chatgpt.md (MCP server exposed over HTTPS).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$ROOT/skill/wordmark-domains"

command -v uv >/dev/null 2>&1 || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }

echo "→ wordmark-domains command (uv tool, editable mode)"
uv tool install --editable "$ROOT" --force --quiet
command -v wordmark-domains >/dev/null 2>&1 \
  || echo "  WARNING: $(uv tool dir --bin) is not on your PATH — run: uv tool update-shell"

link_skill() {
  local dir="$1" label="$2" dest="$1/$3"
  mkdir -p "$dir"
  if [[ -e "$dest" && ! -L "$dest" ]]; then
    echo "  $label: $dest already exists and is not a link — left as is"
    return
  fi
  ln -sfn "$SKILL" "$dest"
  echo "→ $label skill: $dest"
}
link_skill "$HOME/.claude/skills" "Claude Code" "wordmark-domains"
link_skill "$HOME/.agents/skills" "Codex" "wordmark-domains"

if [[ "${1:-}" == "--mcp" ]]; then
  if command -v claude >/dev/null 2>&1; then
    claude mcp add --scope user wordmark-domains -- wordmark-domains mcp \
      && echo "→ MCP server registered in Claude Code"
  else
    echo "  claude not found: MCP server not registered"
  fi
fi

cat <<MSG

Done. Restart Claude Code or Codex so they see the skill, then ask for
example: "find names on the theme of the sea with the .com and .ai available".
First step: wordmark-domains setup (onboarding, optional API keys).
MSG
