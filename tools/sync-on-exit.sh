#!/usr/bin/env bash
# Commit any work in this repo and push it to origin/main.
#
# Intended to be wired as a Claude Code SessionEnd hook (see README,
# "Automatic sync on session end"). It does nothing on its own.
#
# Design notes:
#   - Never blocks or fails the session: always exits 0.
#   - Only acts when the session's working directory is inside this repo.
#   - Never stages secrets, never force-pushes, never rewrites history.
#   - Gives up on a hung network instead of waiting forever.
set -uo pipefail

REPO="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
LOG="${HOME}/.claude/sync-on-exit.log"
BRANCH="main"

export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=10"

log() { printf '%s %s\n' "$(date -Is)" "$*" >>"$LOG"; }

# Consume the hook payload from stdin so the writer never blocks.
payload=""
if [ ! -t 0 ]; then payload="$(cat)"; fi

cwd=""
reason=""
if [ -n "$payload" ]; then
  parsed="$(printf '%s' "$payload" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    d = {}
print(d.get("cwd") or "")
print(d.get("reason") or "")
' 2>/dev/null)"
  cwd="$(printf '%s\n' "$parsed" | sed -n 1p)"
  reason="$(printf '%s\n' "$parsed" | sed -n 2p)"
fi

# Only run for sessions rooted in this repository.
if [ -n "$cwd" ]; then
  case "$cwd" in
    "$REPO" | "$REPO"/*) ;;
    *)
      log "skip: session cwd '$cwd' is outside $REPO"
      exit 0
      ;;
  esac
fi

cd "$REPO" 2>/dev/null || { log "skip: $REPO does not exist"; exit 0; }
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { log "skip: $REPO is not a git repo"; exit 0; }

# One run at a time; a concurrent session can skip safely.
mkdir -p "$(dirname "$LOG")" 2>/dev/null
exec 9>"${LOG}.lock"
if ! flock -n 9; then
  log "skip: another sync is already running"
  exit 0
fi

git add -A 2>>"$LOG" || { log "git add failed"; exit 0; }

if git diff --cached --quiet; then
  log "nothing to commit (reason=${reason:-unknown})"
  exit 0
fi

# Refuse to publish obvious secrets even if .gitignore missed them.
if git diff --cached --name-only | grep -qE '(^|/)\.env($|\.)|\.pem$|\.key$|(^|/)id_(ed25519|rsa)$'; then
  log "abort: sensitive file staged, committing nothing"
  exit 0
fi

if ! git commit -q \
  -m "chore: sync session changes ($(date +%Y-%m-%d))" \
  -m "Committed automatically by tools/sync-on-exit.sh when a Claude Code session ended.

Co-Authored-By: Claude Code <noreply@anthropic.com>" 2>>"$LOG"; then
  log "commit failed"
  exit 0
fi

if git push origin "$BRANCH" >>"$LOG" 2>&1; then
  log "pushed $(git rev-parse --short HEAD) to origin/$BRANCH"
else
  log "push failed; commit kept locally at $(git rev-parse --short HEAD)"
fi

exit 0
