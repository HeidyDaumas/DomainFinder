#!/usr/bin/env bash
# Installs domain-finder for Claude Code and Codex. Everything can be undone:
#   uv tool uninstall domain-finder
#   rm ~/.claude/skills/domain-finder* ~/.agents/skills/domain-finder*   (links)
#
#   ./install.sh          command + skill (Claude Code, Codex)
#   ./install.sh --mcp    also registers the MCP server in Claude Code
# ChatGPT: see docs/chatgpt.md (MCP server exposed over HTTPS).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$ROOT/skill/domain-finder"

command -v uv >/dev/null 2>&1 || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }

# --- Former name: wordmark-domains (renamed DomainFinder on 2026-12-01) --------
# Removes only what belonged to this tool: skill links that are dangling or point
# into this repository, the old command when its install no longer exists or came
# from here, and moves the old settings, cache and results folders if the new
# ones do not exist yet. Nothing else is touched.
for dir in "$HOME/.claude/skills" "$HOME/.agents/skills"; do
  for old in wordmark-domains wordmark-domains-update; do
    link="$dir/$old"
    [[ -L "$link" ]] || continue
    target="$(readlink "$link")"
    if [[ ! -e "$link" || "$target" == "$ROOT"/* ]]; then
      rm "$link" && echo "→ removed the old skill link $link"
    fi
  done
done
receipt="$(uv tool dir 2>/dev/null)/wordmark-domains/uv-receipt.toml"
if [[ -f "$receipt" ]]; then
  src="$(sed -n 's/.*editable = "\([^"]*\)".*/\1/p' "$receipt" | head -1)"
  if [[ -z "$src" || ! -d "$src" || "$src" == "$ROOT" ]]; then
    uv tool uninstall wordmark-domains >/dev/null 2>&1 && echo "→ removed the old wordmark-domains command"
  fi
fi
move_old() {   # old new label
  if [[ -d "$1" && ! -e "$2" ]]; then
    mkdir -p "$(dirname "$2")" && mv "$1" "$2" && echo "→ moved the old $3 to $2"
  fi
}
move_old "${XDG_CONFIG_HOME:-$HOME/.config}/wordmark-domains" "${XDG_CONFIG_HOME:-$HOME/.config}/domain-finder" "settings"
move_old "$HOME/.cache/wordmark-domains" "$HOME/.cache/domain-finder" "cache"
move_old "$HOME/wordmark-domains-runs" "$HOME/domain-finder-runs" "results"

echo "→ domain-finder command (uv tool, editable mode)"
uv tool install --editable "$ROOT" --force --quiet
command -v domain-finder >/dev/null 2>&1 \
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
for name in domain-finder domain-finder-update; do
  SKILL="$ROOT/skill/$name"
  link_skill "$HOME/.claude/skills" "Claude Code" "$name"
  link_skill "$HOME/.agents/skills" "Codex" "$name"
done

if [[ "${1:-}" == "--mcp" ]]; then
  if command -v claude >/dev/null 2>&1; then
    claude mcp add --scope user domain-finder -- domain-finder mcp \
      && echo "→ MCP server registered in Claude Code"
  else
    echo "  claude not found: MCP server not registered"
  fi
fi

cat <<MSG

Installed. Next step: the setup (onboarding), right now:

  domain-finder setup --json
  then follow skill/domain-finder/references/onboarding.md
  (extensions, budget, consent for protected sale pages, optional API keys)

AI agent running this script: guide the user through that setup in this same
session, as described in AGENTS.md, before reporting that you are done.

Afterwards, restart Claude Code or Codex so they load the skill, then ask for
example: "find names on the theme of the sea with the .com and .ai available".
MSG
