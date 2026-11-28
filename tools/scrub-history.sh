#!/usr/bin/env bash
# Remove private addresses and backend ports from every commit, on request only.
#
# This rewrites history. The scrubbed text comes from tools/redact-public.py --stdin,
# which derives the literal addresses from the local inventory, so nothing sensitive is
# stored in this script. Run it from the project root on a clean tree:
#
#   tools/scrub-history.sh            # dry run, prints the rewritten commits
#   tools/scrub-history.sh --apply    # rewrite and force-push
#
# After rewriting, every commit SHA changes. Anyone who already cloned this repo keeps
# the old objects until they re-clone, and GitHub keeps unreferenced objects reachable
# for a while, so ask GitHub support to purge the cache if the old SHAs matter.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
APPLY=${1:-}

# The filter runs inside each old commit's tree, where tools/redact-public.py may not
# exist yet, so copy the current script to a temp dir outside the work tree.
REDACTOR=$(mktemp -d)/redact-public.py
cp tools/redact-public.py "$REDACTOR"
trap 'rm -rf "$(dirname "$REDACTOR")"' EXIT
FILTER="git ls-files -z | xargs -0 python3 -I $REDACTOR --in-place"

if [ -n "$(git status --porcelain)" ]; then
  echo "Working tree is not clean. Commit or stash first." >&2
  exit 1
fi

if [ "$APPLY" != "--apply" ]; then
  echo "Dry run over all refs:"
  FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --tree-filter "$FILTER" -- --all
  git for-each-ref --format='%(refname) -> %(objectname:short)' refs/heads
  echo
  echo "Nothing pushed. Re-run with --apply to keep this rewrite and force-push."
  echo "To undo this dry run: git update-ref -d refs/original/refs/heads/main"
  exit 0
fi

FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --tree-filter "$FILTER" -- --all
echo
echo "Verifying that no commit still contains a private address..."
if git log --all -G'(192\.168\.|2a04:<port>)' --oneline | grep .; then
  echo "Old addresses still reachable; investigate before pushing." >&2
  exit 1
fi
echo "Clean. Force-pushing with lease."

git for-each-ref --format='delete %(refname)' refs/original/ | git update-ref --stdin
git reflog expire --expire=now --all
git gc --prune=now --aggressive
git push --force-with-lease origin main
