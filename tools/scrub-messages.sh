#!/usr/bin/env bash
# Remove private service names from every commit message. Destructive: rewrite plus push.
#
#   tools/scrub-messages.sh            # rehearse in a temp clone, this repo untouched
#   tools/scrub-messages.sh --apply    # rewrite and force-push
#
# The replacement table lives in infra/inventory.json (gitignored), so no private name is
# stored in a tracked file. Commit content is not touched; use tools/scrub-history.sh for
# that.
set -euo pipefail

ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT"
APPLY=${1:-}

if [ -n "$(git status --porcelain)" ]; then
  echo "Working tree is not clean. Commit or stash first." >&2
  exit 1
fi

REMOTE_TIP=$(git rev-parse --verify refs/remotes/origin/main 2>/dev/null || true)

FILTER="python3 -I $ROOT/tools/rewrite-message.py"

if [ "$APPLY" != "--apply" ]; then
  SCRATCH=$(mktemp -d)/rehearsal
  trap 'rm -rf "$(dirname "$SCRATCH")"' EXIT
  git clone -q "$ROOT" "$SCRATCH"
  BEFORE=$(git -C "$SCRATCH" log --all --format=%H)
  ( cd "$SCRATCH" && FILTER_BRANCH_SQUELCH_WARNING=1 \
      git filter-branch --msg-filter "$FILTER" -- --all ) 2>&1 | tr '\r' '\n' | grep -v '^Rewrite '
  AFTER=$(git -C "$SCRATCH" log --all --format=%H)
  echo
  echo "Commits whose SHA changed: $(printf '%s\n%s\n' "$BEFORE" "$AFTER" | sort | uniq -u | wc -l)"
  echo "Messages still naming a private service:"
  ( cd "$SCRATCH" && git log --all --format=%B | python3 -I tools/rewrite-message.py | diff - <(git log --all --format=%B) >/dev/null && echo "none" || echo "check manually" )
  echo
  echo "This repository is unchanged. Re-run with --apply to rewrite it and force-push."
  exit 0
fi

git for-each-ref --format='delete %(refname)' refs/original/ 2>/dev/null | git update-ref --stdin || true
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --msg-filter "$FILTER" -- --all
git for-each-ref --format='delete %(refname)' refs/original/ | git update-ref --stdin
git reflog expire --expire=now --all
git gc --prune=now --aggressive

if [ -n "$REMOTE_TIP" ]; then
  git push --force-with-lease="main:$REMOTE_TIP" origin main
else
  git push --force origin main
fi
