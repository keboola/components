#!/usr/bin/env bash
# Says what to do about Devin Review on the head commit of a PR, in one line: "<VERDICT>: <what to do>", followed
# by Devin's own words when it posted a status. Read-only. Used by ready-pr.sh and by review-loop (step 0), so both
# follow the same rules (docs/adr/0008-devin-review-finds-bugs-bot-approves.md).
#   DONE   Devin finished the head commit (or the repository is not in SHIP_DEVIN_REPOS): go on.
#   WAIT   Devin is not done yet: read it again in a few minutes.
#   ACT    the agent can fix the cause itself (a merge conflict, a dropped webhook).
#   HUMAN  stop and hand the PR to a human (spend limit, credits, skipped or failed review, stuck run).
# Devin posts the commit status "Devin Review": pending, then success also with findings, which it posts just before
# the status flips (hence the 120 s). At its spend limit it posts success "Full review skipped: auto-review spend
# limit reached" on every push; a manual /devin review would still run and spend past the limit.
#
# Usage: scripts/devin-status.sh <pr> [worktree-path]
set -euo pipefail

pr=${1:?usage: scripts/devin-status.sh <pr> [worktree-path]}
wt=${2:-}
source "$(cd "$(dirname "$0")" && pwd)/ship.config.sh"
if [[ -n $wt ]]; then export GH_REPO=${GH_REPO:-$(ship_repo "$(cd "$wt" && pwd)")}; fi
# gh repo view ignores GH_REPO: take the worktree's repository when one is given
repo=${GH_REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
export GH_REPO=$repo

if [[ " ${SHIP_DEVIN_REPOS:-} " != *" $repo "* ]]; then
  echo "DONE: Devin Review does not run in $repo"
  exit 0
fi

head=$(gh pr view "$pr" --json headRefOid --jq .headRefOid)
limit_human='HUMAN: Devin Review stopped at its spend limit. A human raises the limit or turns auto-review back on
  for this PR in Devin, or marks the PR ready by hand. Never comment /devin review: it would spend past the limit.'

verdict=$(gh api "repos/$repo/commits/$head/status?per_page=100" --jq '
  [.statuses[] | select(.context == "Devin Review")][0] as $s
  | if $s == null then "NONE"
    else ($s.description // "") as $d
    | ((now - ($s.updated_at | fromdateiso8601)) / 60 | floor) as $age
    | (if ($d | test("spend limit|no credits"; "i")) then "LIMIT"
      elif ($d | test("merge conflict"; "i")) then "ACT: resolve the conflicts with the base branch and push"
      elif $s.state == "pending" and $age >= 15 then "HUMAN: Devin Review has been analysing for \($age) min"
      elif $s.state == "pending" then "WAIT: Devin Review is analysing the head commit"
      elif $s.state != "success" or ($d | test("skip"; "i")) then "HUMAN: Devin Review did not review the head commit"
      elif $age < 2 then "WAIT: Devin Review finished less than 2 min ago; its findings may still come"
      else "DONE: Devin Review finished the head commit" end)
      + " (Devin Review: \($s.state), \"\($d)\")"
    end')

if [[ $verdict == LIMIT* ]]; then verdict="$limit_human${verdict#LIMIT}"; fi
if [[ $verdict != NONE ]]; then
  echo "$verdict"
  exit 0
fi

# No status on the head. After a spend-limit skip Devin may stay silent: never ask it again past its limit.
# A gh error stops the script (set -e), so a failed read never ends in the /devin review advice below.
shas=$(gh pr view "$pr" --json commits --jq '.commits[-30:][].oid')
for sha in $shas; do
  seen=$(gh api "repos/$repo/commits/$sha/statuses?per_page=100" \
    --jq '.[] | select(.context == "Devin Review") | .description // ""')
  if grep -qiE 'spend limit|no credits' <<<"$seen"; then
    echo "$limit_human (no status on the head; an earlier commit of this PR got the spend-limit skip)"
    exit 0
  fi
done
echo "WAIT: Devin Review has not started on the head commit. 10 min after the push: comment /devin review once;"
echo "  no status 10 min after that comment: HUMAN, hand the PR to a human."
