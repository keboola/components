#!/usr/bin/env bash
# Squash-merges one PR once GitHub knows it is mergeable and its checks pass, confirms it is MERGED and only then
# removes its worktree and local branch (SHIP_KEEP_WORKTREE=1 leaves both, see ship.config.sh). Stops when CI never
# started on the head commit (ship_ci_not_started in ship.config.sh). Run it from any checkout of this repo; the
# rebase and local gates come first.
#
# Usage: scripts/merge-pr.sh <pr> [worktree-path]
set -euo pipefail

pr=${1:?usage: scripts/merge-pr.sh <pr> [worktree-path]}
wt=${2:-}
# ship-pr.sh runs a temporary copy of this script and passes SHIP_CONFIG; run directly, the config sits next to it
source "${SHIP_CONFIG:-$(cd "$(dirname "$0")" && pwd)/ship.config.sh}"

main=""
if [[ -n $wt ]]; then
  wt=$(cd "$wt" && pwd)
  main=$(ship_main "$wt")
  export GH_REPO=${GH_REPO:-$(ship_repo "$wt")}
  if git -C "$wt" grep -n '^<<<<<<< '; then
    echo "conflict markers in $wt (above); resolve them, commit, push, then run this again" >&2
    exit 1
  fi
fi

if [[ $(gh pr view "$pr" --json isDraft --jq .isDraft) == true ]]; then
  echo "PR $pr is a draft: finish its reviews, then scripts/ready-pr.sh $pr (starts the PR reviewer bot)" >&2
  exit 1
fi

mergeable=UNKNOWN
for _ in $(seq 30); do
  mergeable=$(gh pr view "$pr" --json mergeable --jq .mergeable)
  [[ $mergeable != UNKNOWN ]] && break
  sleep 5
done
case $mergeable in
  MERGEABLE) ;;
  CONFLICTING)
    echo "PR $pr conflicts with the base branch: rebase it (git fetch origin && git rebase origin/<base>), keep teammates' merged" >&2
    echo "changes and adapt yours, re-run the gates, git push --force-with-lease, then run this again" >&2
    exit 1 ;;
  *) echo "PR $pr mergeable state is still $mergeable after 150 s; try again" >&2; exit 1 ;;
esac

checks=$(gh pr checks "$pr" 2>&1) || true
if [[ $checks == *"no checks reported"* ]]; then
  echo "PR $pr has no CI checks; the local gates are the gate"
else
  gh pr checks "$pr" --watch --fail-fast
fi
# Without this, enqueueing fails on the missing required check and the `gh pr merge` fallback below turns
# auto-merge on instead.
no_ci=$(ship_ci_not_started "$pr")
if [[ -n $no_ci ]]; then
  echo "$no_ci" >&2
  echo "PR $pr: nothing enqueued or merged, auto-merge not turned on" >&2
  exit 1
fi

branch=$(gh pr view "$pr" --json headRefName --jq .headRefName)
base=$(gh pr view "$pr" --json baseRefName --jq .baseRefName)
queue=$(gh api "repos/{owner}/{repo}/rules/branches/$base" --jq 'any(.[]; .type == "merge_queue")' 2>/dev/null || echo false)
if [[ $queue == true ]]; then
  # The merge queue owns the strategy and the commit message; we only enqueue the PR. Required checks run again
  # on the merged result. Auto-merge set before the approval did not enqueue the PR (unverified why), and on
  # 2026-11-04 a plain `gh pr merge` exited without enqueueing either, so the PR is enqueued with the GraphQL
  # `enqueuePullRequest` mutation after the approval; `gh pr merge` is only the fallback.
  read -r decision auto < <(gh pr view "$pr" --json reviewDecision,autoMergeRequest \
    --jq '[(.reviewDecision // "" | if . == "" then "NONE" else . end), (.autoMergeRequest != null)] | @tsv')
  if [[ $decision != APPROVED ]]; then
    echo "PR $pr: waiting for an approval (review decision: ${decision:-none}); auto-merge not turned on" >&2
    exit 1
  fi
  if [[ $auto == true ]]; then
    echo "PR $pr: auto-merge is on, turning it off before enqueueing"
    gh pr merge "$pr" --disable-auto
  fi
  echo "PR $pr: approved, enqueueing in the merge queue"
  pr_id=$(gh pr view "$pr" --json id --jq .id)
  if ! gh api graphql -f query='mutation($id: ID!) { enqueuePullRequest(input: {pullRequestId: $id}) {
      mergeQueueEntry { position } } }' -f id="$pr_id" --jq '"queued at position \(.data.enqueuePullRequest.mergeQueueEntry.position)"'; then
    echo "enqueuePullRequest failed; trying gh pr merge" >&2
    gh pr merge "$pr" || echo "gh pr merge exited non-zero; checking the PR state" >&2
  fi
  tries=$(( ${SHIP_MERGE_WAIT_MIN:-60} * 6 ))
else
  # The squash body is the branch's commit messages without co-author trailers.
  body=$(gh api "repos/{owner}/{repo}/pulls/$pr/commits" --paginate --jq '.[].commit.message + "\n"' \
    | grep -viE '^co-authored-by:' || true)
  # --delete-branch also removes the local worktree and branch, so not with SHIP_KEEP_WORKTREE=1 (the remote branch is
  # deleted below either way). It can exit non-zero after a successful merge (e.g. the local branch is checked out in
  # a worktree); the state check below decides.
  delete_branch=--delete-branch
  [[ $SHIP_KEEP_WORKTREE != 0 ]] && delete_branch=""
  gh pr merge "$pr" --squash $delete_branch --body "$body" \
    || echo "gh pr merge exited non-zero; checking the PR state" >&2
  tries=12
fi

state=""
for _ in $(seq "$tries"); do
  state=$(gh pr view "$pr" --json state --jq .state)
  [[ $state == MERGED || $state == CLOSED ]] && break
  sleep 10
done
if [[ $state != MERGED ]]; then
  echo "PR $pr is $state, not MERGED; worktree and branch kept." >&2
  echo "If it left the merge queue, read the failed check or the missing approval on the PR, fix it, run this again." >&2
  exit 1
fi
echo "PR $pr merged"

if git ls-remote --exit-code --heads origin "$branch" >/dev/null; then
  git push -q origin --delete "$branch"
fi
if [[ $SHIP_KEEP_WORKTREE != 0 ]]; then
  if [[ -n $wt ]]; then
    echo "SHIP_KEEP_WORKTREE=$SHIP_KEEP_WORKTREE: left the worktree $wt and the local branch $branch; removing them is someone else's step"
  fi
  exit 0
fi
# Newer gh already removes the local worktree and branch on --delete-branch; clean up whatever is left.
if [[ -n $wt ]] && git -C "$main" worktree list --porcelain | grep -qx "worktree $wt"; then
  # git refuses to remove a worktree with a submodule (the private repo's public/) without --force, so check for
  # uncommitted work ourselves, submodules included, and force only a clean worktree
  if [[ -n $(git -C "$wt" status --porcelain --ignore-submodules=none) ]]; then
    echo "worktree $wt has uncommitted changes; look at them, then: git worktree remove --force $wt" >&2
    exit 1
  fi
  git -C "$main" worktree remove --force "$wt"
fi
if [[ -n $main ]] && git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
  git -C "$main" branch -D "$branch"
fi
