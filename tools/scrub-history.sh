#!/usr/bin/env bash
# Remove private addresses and backend ports from every commit. Destructive: it rewrites
# every commit SHA and force-pushes.
#
# Usage, from the project root, on a clean tree, right after committing everything:
#
#   tools/scrub-history.sh            # rehearse in a scratch clone, print what changes
#   tools/scrub-history.sh --apply    # rewrite this repository and force-push
#
# The dry run clones the repo to a temp directory and rewrites the clone, so this
# repository is never modified unless you pass --apply.
#
# What it strips: LAN and Tailscale addresses, the origin IPv6, and the ports listed in
# infra/inventory.json (published backends plus meta.retired_ports). It only edits the
# allowlisted document files in tools/redact-public.py, so scripts and generated files
# from old commits are untouched unless they carry an address.
#
# After --apply, every commit SHA changes. GitHub keeps the old objects reachable for a
# while and forks keep them forever; ask GitHub support to purge cached views of the old
# commits if that matters.
set -euo pipefail

ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT"
APPLY=${1:-}

if [ -n "$(git status --porcelain)" ]; then
  echo "Working tree is not clean. Commit or stash first." >&2
  exit 1
fi

if [ "$APPLY" != "--apply" ]; then
  SCRATCH=$(mktemp -d)/rehearsal
  trap 'rm -rf "$(dirname "$SCRATCH")"' EXIT
  git clone -q "$ROOT" "$SCRATCH"
  REDACTOR=$(mktemp -d)/redact-public.py
  trap 'rm -rf "$(dirname "$SCRATCH")" "$(dirname "$REDACTOR")"' EXIT
  cp tools/redact-public.py "$REDACTOR"
  FILTER="git ls-files -z | xargs -0 python3 -I $REDACTOR --in-place; git ls-files -z | xargs -0 python3 -I $REDACTOR --names-in-place"

# The inventory is gitignored and absent from a fresh clone, so hand the filter its path.
export CLAUDE_REDACT_INVENTORY="$ROOT/infra/inventory.json"

  BEFORE=$(git -C "$SCRATCH" log --all --format=%H)
  ( cd "$SCRATCH" && FILTER_BRANCH_SQUELCH_WARNING=1 \
      git filter-branch --tree-filter "$FILTER" -- --all ) 2>&1 | tr '\r' '\n' | grep -v '^Rewrite '
  AFTER=$(git -C "$SCRATCH" log --exclude=refs/original/* --all --format=%H)
  git -C "$SCRATCH" for-each-ref --format='delete %(refname)' refs/original/ \
    | git -C "$SCRATCH" update-ref --stdin || true

  echo
  echo "Commits whose SHA changed: $(printf '%s\n%s\n' "$BEFORE" "$AFTER" | sort | uniq -u | wc -l)"
  echo "Remaining leaks:"
  ( cd "$SCRATCH" && python3 -I tools/redact-public.py --scan-history || true )
  echo
  echo "This repository is unchanged. Re-run with --apply to rewrite it and force-push."
  exit 0
fi

REDACTOR=$(mktemp -d)/redact-public.py
trap 'rm -rf "$(dirname "$REDACTOR")"' EXIT
cp tools/redact-public.py "$REDACTOR"
FILTER="git ls-files -z | xargs -0 python3 -I $REDACTOR --in-place; git ls-files -z | xargs -0 python3 -I $REDACTOR --names-in-place"

# The inventory is gitignored and absent from a fresh clone, so hand the filter its path.
export CLAUDE_REDACT_INVENTORY="$ROOT/infra/inventory.json"

# Remember the real remote tip before the rewrite: filter-branch also rewrites the
# remote-tracking ref, which would make a plain --force-with-lease meaningless.
REMOTE_TIP=$(git ls-remote origin refs/heads/main 2>/dev/null | awk '{print $1}')
[ -n "$REMOTE_TIP" ] || REMOTE_TIP=$(git rev-parse --verify refs/remotes/origin/main 2>/dev/null || true)

# Clear backups from a previous attempt, or filter-branch refuses to start.
git for-each-ref --format='delete %(refname)' refs/original/ 2>/dev/null | git update-ref --stdin || true

# The filter runs inside each old commit's tree, where tools/redact-public.py does not
# exist yet, so it uses the copy above.
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --tree-filter "$FILTER" -- --all
echo
echo "Verifying that no commit still contains a private address, port or service name..."
git for-each-ref --format='delete %(refname)' refs/original/ | git update-ref --stdin
if ! python3 -I tools/redact-public.py --scan-history >/dev/null; then
  echo "Old addresses still reachable; investigate before pushing." >&2
  exit 1
fi
echo "Clean. Force-pushing with lease."

git for-each-ref --format='delete %(refname)' refs/original/ | git update-ref --stdin
git reflog expire --expire=now --all
git gc --prune=now --aggressive
if [ -n "$REMOTE_TIP" ]; then
  git push --force-with-lease="main:$REMOTE_TIP" origin main
else
  git push --force origin main
fi
