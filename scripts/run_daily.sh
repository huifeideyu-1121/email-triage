#!/bin/bash
# email-triage — daily scheduled run (triggered by launchd or cron).
# Triages the last 24h of mail via Claude Code headless, writes a digest, marks read.
# Requires: Claude Code CLI logged in, and the machine awake at run time.
set -u

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

# Uncomment + set if your network needs a proxy to reach mail servers / Claude:
# export http_proxy="http://127.0.0.1:7890"; export https_proxy="$http_proxy"

CLAUDE="$(command -v claude || echo "$HOME/.local/bin/claude")"
LOG="$SKILL_DIR/state/cron.log"
mkdir -p "$(dirname "$LOG")"

echo "===== $(date '+%F %T') start =====" >> "$LOG"

PROMPT='Use the email-triage skill to triage the past 24 hours of email. Steps: (1) run scripts/mailbox.py fetch --since-hours 24; (2) classify each message per SKILL.md and write a Markdown digest to <digest_dir>/<YYYY-MM>/email-digest-<YYYY-MM-DD>.md; (3) once the file is written and non-empty, run scripts/mailbox.py mark-read (only if auto_mark_read is true). Report category counts briefly.'

"$CLAUDE" -p "$PROMPT" --dangerously-skip-permissions >> "$LOG" 2>&1
RC=$?
echo "===== $(date '+%F %T') done (rc $RC) =====" >> "$LOG"
