#!/usr/bin/env bash
# Pushes the worktree's branch (force-with-lease: the gate may have rebased it), opens the PR as a draft (or reuses
# the open one) and, with SHIP_AUTOMERGE=1, runs scripts/merge-pr.sh, which merges a PR that is already ready and
# approved (it refuses a draft). With SHIP_AUTOMERGE=0 it stops at the draft: answer its reviews
# (agents/playbooks/review-loop.md), then scripts/ready-pr.sh marks it ready, which starts the PR reviewer bot; run
# merge-pr.sh after the approval.
# Run ship-gate.sh first. Exits with merge-pr's code.
#
# Usage: scripts/ship-pr.sh <worktree> <title> <body-file>
set -euo pipefail

wt=${1:?usage: scripts/ship-pr.sh <worktree> <title> <body-file>}
title=${2:?usage: scripts/ship-pr.sh <worktree> <title> <body-file>}
body=${3:?usage: scripts/ship-pr.sh <worktree> <title> <body-file>}
here=$(cd "$(dirname "$0")" && pwd)
wt=$(cd "$wt" && pwd)
body=$(cd "$(dirname "$body")" && pwd)/$(basename "$body")
[[ -f $body ]] || { echo "body file $body not found" >&2; exit 1; }
cd "$wt"   # the worktree's own settings and repository, whatever folder this runs from
source "$here/ship.config.sh"
export SHIP_CONFIG="$here/ship.config.sh"   # for the copied merge-pr.sh
main=$(ship_main "$wt")
export GH_REPO=${GH_REPO:-$(ship_repo "$wt")}
branch=$(git -C "$wt" rev-parse --abbrev-ref HEAD)

# The title and body go to GitHub without passing through any file of the branch: a public repository checks them too.
target=$(tr '[:upper:]' '[:lower:]' <<<"$GH_REPO" | sed -E 's#^(https?://)?(git@)?github\.com[:/]##; s#/$##; s#\.git$##')
if [[ " $SHIP_PUBLIC_REPOS " == *" $target "* ]]; then
  { printf '%s\n' "$title"; cat "$body"; } | python3 "$here/../tools/public-check" --text - \
    || { echo "remove the internal marker from the PR title or body, then run ship-pr.sh again" >&2; exit 1; }
fi

git -C "$wt" push -u --force-with-lease origin "$branch"

pr=$(gh pr list --head "$branch" --state open --json number --jq '.[0].number // empty')
if [[ -n $pr ]]; then
  echo "reusing open PR #$pr"
else
  url=$(gh pr create --draft --base "$SHIP_BASE" --head "$branch" --title "$title" --body-file "$body")
  echo "$url"
  pr=${url##*/}
fi

if [[ ${SHIP_AUTOMERGE:-1} != 1 ]]; then
  echo "SHIP_AUTOMERGE=0: PR #$pr is open as a draft. Answer its reviews (review-loop), then"
  echo "scripts/ready-pr.sh $pr $wt (starts the PR reviewer bot); after the approval scripts/merge-pr.sh $pr $wt"
  exit 0
fi

# merge-pr.sh removes the worktree: run a copy of the branch's version from the main checkout.
script=$(mktemp)
cp "$(dirname "$SHIP_CONFIG")/merge-pr.sh" "$script"
set +e
(cd "$main" && bash "$script" "$pr" "$wt")
rc=$?
rm -f "$script"
exit $rc
