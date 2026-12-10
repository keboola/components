#!/usr/bin/env bash
# Marks a draft PR ready for review once its draft-stage reviews are done; that starts the PR reviewer bot, which
# runs on ready-for-review. Refuses while a check fails, a review thread is unresolved, a requested review is
# pending, CI never started on the head commit (ship_ci_not_started in ship.config.sh) or, in a repository listed
# in SHIP_DEVIN_REPOS, Devin Review is not done with the head commit (scripts/devin-status.sh says why and what to
# do). On a PR that is already ready it re-requests the bot when the bot has not reviewed the head commit (fix
# commits pushed after its review), with the same Devin, thread and CI-started checks first.
# A PR authored by a GitHub App (login ending in [bot]): the reviewer bot checks the author's write permission on
# ready for review, and an App has none, so it does not start; a human with write access must request it.
#
# Usage: scripts/ready-pr.sh <pr> [worktree-path]
set -euo pipefail

pr=${1:?usage: scripts/ready-pr.sh <pr> [worktree-path]}
wt=${2:-}
source "$(cd "$(dirname "$0")" && pwd)/ship.config.sh"
if [[ -n $wt ]]; then export GH_REPO=${GH_REPO:-$(ship_repo "$(cd "$wt" && pwd)")}; fi
bot=${SHIP_REVIEW_BOT:-keboola-pr-reviewer-bot}
# gh repo view ignores GH_REPO: take the worktree's repository when one is given
repo=${GH_REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
export GH_REPO=$repo

read -r state draft head author < <(gh pr view "$pr" --json state,isDraft,headRefOid,author \
  --jq '[.state, .isDraft, .headRefOid, .author.login] | @tsv')
[[ $state == OPEN ]] || { echo "PR $pr is $state, not open" >&2; exit 1; }
# Why Devin Review has not finished the head commit and what to do (scripts/devin-status.sh); prints nothing when
# it has, or when the repository is not in SHIP_DEVIN_REPOS.
devin_problem() {
  local v
  v=$("$(dirname "$0")/devin-status.sh" "$pr") || v="could not read the Devin Review status (above)"
  [[ $v == DONE:* ]] || echo "${v:-could not read the Devin Review status}"
}
open_threads() {
  gh api graphql -F owner="${repo%/*}" -F repo="${repo#*/}" -F number="$pr" -f query='
query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){pullRequest(number:$number){
 reviewThreads(first:100){nodes{isResolved path line}}}}}' \
    --jq '[.data.repository.pullRequest.reviewThreads.nodes[] | select(.isResolved | not)
    | "\(.path):\(.line // "-")"] | join(", ")'
}
app_note() {
  if [[ $author == *"[bot]" || $author == app/* ]]; then
    echo "NOTE: PR $pr is authored by the GitHub App $author. $bot does not start on such a PR (it needs a" >&2
    echo "write-access author or requester): ask a human with write access to request $bot." >&2
  fi
}

if [[ $draft != true ]]; then
  seen=$(gh api --paginate "repos/$repo/pulls/$pr/reviews" \
    --jq ".[] | select(.user.login | startswith(\"$bot\")) | .commit_id" | tail -n 1)
  requested=$(gh api "repos/$repo/pulls/$pr/requested_reviewers" \
    --jq "[.users[].login | select(startswith(\"$bot\"))] | length")
  if [[ $seen == "$head" ]]; then
    echo "PR $pr is ready and $bot has reviewed the head commit; nothing to do"
  elif [[ $requested != 0 ]]; then
    echo "PR $pr is ready and $bot is already requested (or reviewing); nothing to do"
    app_note
  else
    devin=$(devin_problem)
    open=$(open_threads)
    no_ci=$(ship_ci_not_started "$pr")
    if [[ -n $devin ]]; then echo "$devin" >&2; fi
    if [[ -n $open ]]; then echo "unresolved review threads (answer them with review-loop): $open" >&2; fi
    if [[ -n $no_ci ]]; then echo "$no_ci" >&2; fi
    if [[ -n $devin || -n $open || -n $no_ci ]]; then
      echo "PR $pr: not re-requesting $bot yet; finish the above, then run this again" >&2
      exit 1
    fi
    echo "PR $pr is ready, but $bot has not reviewed the head commit ${head:0:8}: re-requesting it"
    gh api -X POST "repos/$repo/pulls/$pr/requested_reviewers" -f "reviewers[]=$bot" --silent
    app_note
  fi
  exit 0
fi

blocked=0
failed=$(gh pr view "$pr" --json statusCheckRollup --jq '[.statusCheckRollup[]
  | select((.conclusion // .state) as $c | ["FAILURE","ERROR","TIMED_OUT","STARTUP_FAILURE","ACTION_REQUIRED"] | index($c))
  | (.name // .context)] | join(", ")')
if [[ -n $failed ]]; then echo "failing checks: $failed" >&2; blocked=1; fi
no_ci=$(ship_ci_not_started "$pr")
if [[ -n $no_ci ]]; then echo "$no_ci" >&2; blocked=1; fi

open=$(open_threads)
if [[ -n $open ]]; then echo "unresolved review threads (answer them with review-loop): $open" >&2; blocked=1; fi

pending=$(gh api "repos/$repo/pulls/$pr/requested_reviewers" \
  --jq "[.users[].login, .teams[].slug | select(startswith(\"$bot\") | not)] | join(\", \")")
if [[ -n $pending ]]; then echo "requested reviews still pending: $pending" >&2; blocked=1; fi

devin=$(devin_problem)
if [[ -n $devin ]]; then echo "$devin" >&2; blocked=1; fi

if [[ $blocked == 1 ]]; then
  echo "PR $pr stays a draft; finish the above, then run this again" >&2
  exit 1
fi
gh pr ready "$pr"
echo "PR $pr is ready for review; $bot starts on it. After the approval: scripts/merge-pr.sh $pr <worktree>"
app_note
