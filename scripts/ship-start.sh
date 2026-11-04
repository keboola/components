#!/usr/bin/env bash
# Starts work on a task: collision check (local worktrees, remote branches, open PRs of the same branch), then a
# worktree from fresh origin/<base>, the project setup command and the next free port.
# Resumes an existing worktree of the same branch. The port is stored in the worktree's git dir.
# Exit 2 = collision (nothing created; SHIP_FORCE=1 proceeds anyway).
#
# Usage: scripts/ship-start.sh <branch>     e.g. cftl-123-retry or ex-foo-pagination
# Last two stdout lines: WORKTREE=<abs path> and PORT=<n>.
set -euo pipefail

branch=${1:?usage: scripts/ship-start.sh <branch>}
[[ $branch =~ ^[a-z0-9][a-z0-9._/-]*$ ]] || { echo "branch must be lower-case [a-z0-9._/-]: $branch" >&2; exit 1; }
source "$(dirname "$0")/ship.config.sh"
command -v gh >/dev/null || { echo "gh is not on PATH" >&2; exit 1; }

main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
wt="$(dirname "$main")/$(basename "$main")$SHIP_WT_SUFFIX/${branch//\//-}"
git -C "$main" fetch -q origin

port_file() { echo "$(git -C "$1" rev-parse --path-format=absolute --git-dir)/ship-port"; }

if [[ -d $wt ]] && git -C "$main" worktree list --porcelain | grep -qx "worktree $wt"; then
  echo "resuming existing worktree $wt" >&2
else
  collisions=0
  if git -C "$main" worktree list --porcelain | grep -qx "branch refs/heads/$branch"; then
    echo "COLLISION: branch $branch is checked out in another worktree" >&2; collisions=1
  fi
  if [[ -n $(git -C "$main" ls-remote --heads origin "$branch") ]]; then
    echo "COLLISION: remote branch $branch exists" >&2; collisions=1
  fi
  open=$(gh pr list --state open --head "$branch" --json number,title,author \
    --jq '.[] | "#\(.number) by \(.author.login): \(.title)"')
  if [[ -n $open ]]; then echo "COLLISION: open PR(s) from $branch:" >&2; echo "$open" >&2; collisions=1; fi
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
