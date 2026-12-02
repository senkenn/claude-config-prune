#!/bin/bash
# Scheduled entry point: runs the skill's collect mode headless, then opens the report (or the log on failure).
#   CLAUDE_BIN             claude executable (default: the one on PATH)
#   CONFIG_PRUNE_DIR       data directory (default: ~/.local/share/config-prune)
#   CONFIG_PRUNE_OPEN_APP  macOS app to open the report with (default: the app registered for .md)
set -euo pipefail
D="${CONFIG_PRUNE_DIR:-$HOME/.local/share/config-prune}"
claude="${CLAUDE_BIN:-$(command -v claude)}"
app="${CONFIG_PRUNE_OPEN_APP:-}"
# Logical path, so it matches the skill path Claude sees when the skill dir is a symlink
scripts="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$D/reports" "$D/logs"
cd "$D"
log="$D/logs/$(date +%Y-%m-%d).log"
report="$D/reports/$(date +%Y-%m-%d).md"

open_file() {
  if [ -n "$app" ]; then open -a "$app" "$1"; else open "$1"; fi
}

# Headless runs cannot write under ~/.claude/, so the data dir lives outside it.
# In permission rules "~/" is the home directory; a single leading "/" would mean the project root.
if "$claude" -p "Run the collect mode of the config-prune skill." \
  --permission-mode dontAsk \
  --allowedTools "Read" "Grep" "Glob" "Agent" "Skill" \
    "Edit(${D/#$HOME/~}/**)" \
    "Bash(python3 -I $scripts/*)" \
    "Bash(gh pr view:*)" "Bash(git ls-remote:*)" "Bash(jq:*)" "Bash(ls:*)" "Bash(git -C:*)" \
  >"$log" 2>&1 && [ -f "$report" ]; then
  open_file "$report"
else
  open_file "$log"
  exit 1
fi
