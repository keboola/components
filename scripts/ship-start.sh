#!/usr/bin/env bash
# Starts work on an issue: collision check (local worktrees, remote branches, open PRs, PRs merged since the issue
# was opened), then a worktree from fresh origin/<base>, the project setup command and the next free port.
# Resumes an existing worktree of the same branch. The port is stored in the worktree's git dir.
# Exit 2 = collision (nothing created; SHIP_FORCE=1 proceeds anyway).
#
# Usage: scripts/ship-start.sh <issue> <slug>
# Last two stdout lines: WORKTREE=<abs path> and PORT=<n>.
set -euo pipefail

issue=${1:?usage: scripts/ship-start.sh <issue> <slug>}
slug=${2:?usage: scripts/ship-start.sh <issue> <slug>}
branch="$issue-$slug"
source "$(dirname "$0")/ship.config.sh"
command -v gh >/dev/null || { echo "gh is not on PATH" >&2; exit 1; }

main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
wt="$(dirname "$main")/$(basename "$main")$SHIP_WT_SUFFIX/$branch"
git -C "$main" fetch -q origin

port_file() { echo "$(git -C "$1" rev-parse --path-format=absolute --git-dir)/ship-port"; }

if [[ -d $wt ]] && git -C "$main" worktree list --porcelain | grep -qx "worktree $wt"; then
  echo "resuming existing worktree $wt" >&2
else
  collisions=0
  while read -r line; do
    p=${line#worktree }
    if [[ $(basename "$p") == "$issue-"* ]]; then echo "COLLISION: local worktree $p" >&2; collisions=1; fi
  done < <(git -C "$main" worktree list --porcelain | grep '^worktree ')
  remote=$(git -C "$main" ls-remote --heads origin "$issue-*" | awk '{print $2}')
  if [[ -n $remote ]]; then echo "COLLISION: remote branch(es): $remote" >&2; collisions=1; fi
  open=$(gh pr list --state open --search "$issue" --json number,title,headRefName,author \
    --jq '.[] | "#\(.number) \(.headRefName) by \(.author.login): \(.title)"')
  if [[ -n $open ]]; then echo "COLLISION: open PR(s) possibly for #$issue:" >&2; echo "$open" >&2; collisions=1; fi
  created=$(gh issue view "$issue" --json createdAt --jq .createdAt 2>/dev/null || true)
  if [[ -n $created ]]; then
    merged=$(gh pr list --state merged --search "$issue merged:>=${created%%T*}" \
      --json number,title,body,author,mergedAt --jq ".[] | select(.mergedAt >= \"$created\")
        | select((.title + \"\\n\" + .body) | test(\"\\\\(#$issue\\\\)|(close[sd]?|fix(e[sd])?|resolve[sd]?|refs) #$issue\\\\b\"; \"i\"))
        | \"#\\(.number) by \\(.author.login): \\(.title)\"")
    if [[ -n $merged ]]; then echo "WARNING: merged PR(s) for #$issue since it was opened:" >&2; echo "$merged" >&2; collisions=1; fi
  else
    echo "warning: cannot read issue #$issue; merged-PR check skipped" >&2
  fi
  if [[ $collisions == 1 && ${SHIP_FORCE:-} != 1 ]]; then
    echo "nothing created; check the above (SHIP_FORCE=1 to proceed anyway)" >&2
    exit 2
  fi
  mkdir -p "$(dirname "$wt")"
  if git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
    git -C "$main" worktree add "$wt" "$branch" >&2
  else
    git -C "$main" worktree add "$wt" -b "$branch" "origin/$SHIP_BASE" >&2
  fi
fi

if [[ -n $SHIP_SETUP ]]; then (cd "$wt" && bash -c "$SHIP_SETUP"); fi

pf=$(port_file "$wt")
if [[ -s $pf ]]; then
  port=$(cat "$pf")
else
  used=" "
  while read -r line; do
    p=${line#worktree }
    if [[ -d $p && -s $(port_file "$p") ]]; then used="$used$(cat "$(port_file "$p")") "; fi
  done < <(git -C "$main" worktree list --porcelain | grep '^worktree ')
  port=$SHIP_PORT_BASE
  while [[ $used == *" $port "* ]] || (echo >/dev/tcp/127.0.0.1/"$port") 2>/dev/null; do
    port=$((port + 1))
  done
  echo "$port" > "$pf"
fi

echo "WORKTREE=$wt"
echo "PORT=$port"
