#!/usr/bin/env bash
# Prints the next free ADR number (4 digits): one above the highest under docs/adr/ on origin/main, in this working
# tree and in the files of open PRs, so two parallel PRs do not take the same number.
#
# Usage: scripts/next-adr.sh
set -euo pipefail

root=$(git rev-parse --show-toplevel)
git -C "$root" fetch -q origin main

max=$(
  {
    git -C "$root" ls-tree --name-only origin/main docs/adr/
    find "$root/docs/adr" -maxdepth 1 -name '[0-9][0-9][0-9][0-9]-*.md'
    gh pr list --state open --limit 200 --json files --jq '.[].files[].path | select(startswith("docs/adr/"))' \
      || echo "warning: open PRs not checked (gh failed)" >&2
  } | sed -nE 's#^(.*/)?([0-9]{4})-[^/]*\.md$#\2#p' | sort -n | tail -1
)
printf '%04d\n' $((10#${max:-0} + 1))
