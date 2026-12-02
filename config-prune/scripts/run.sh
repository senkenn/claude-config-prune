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
: >"$log"
report="$D/reports/$(date +%Y-%m-%d).md"

open_file() {
  if [ -n "$app" ]; then open -a "$app" "$1"; else open "$1"; fi
}

# Headless runs cannot write under ~/.claude/, so the data dir lives outside it.
# In permission rules "~/" is the home directory; a single leading "/" would mean the project root.
# Without --add-dir, Bash commands naming a path outside the data dir are denied even when allowed;
# it does not allow edits, which stay limited to the Edit rule.
# Hooks are off: an unattended run should not set off the user's notification sounds.
ask() {
  "$claude" -p "$1" \
    --permission-mode dontAsk \
    --add-dir "$HOME" \
    --settings '{"disableAllHooks":true}' \
    --allowedTools "Read" "Grep" "Glob" "Agent" "Skill" \
      "Edit(${D/#$HOME/~}/**)" \
      "Bash(python3 -I $scripts/*)" \
      "Bash(gh pr view:*)" "Bash(git ls-remote:*)" "Bash(jq:*)" "Bash(ls:*)" "Bash(git -C:*)" \
    >>"$log" 2>&1
}

# The ablation test runs here, not inside Claude: it takes longer than a Bash tool call may run
rm -rf "$D/work/scenarios.jsonl" "$D/work/ablation"
if ask "Run part A of the config-prune skill's collect mode." &&
  { [ ! -s "$D/work/scenarios.jsonl" ] ||
    python3 -I "$scripts/ablate.py" "$D/work/scenarios.jsonl" --out "$D/work/ablation" >>"$log" 2>&1; } &&
  ask "Run part C of the config-prune skill's collect mode." &&
  [ -f "$report" ]; then
  open_file "$report"
else
  open_file "$log"
  exit 1
fi
