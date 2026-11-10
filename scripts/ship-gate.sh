#!/usr/bin/env bash
# Local gate before a PR: fetch + rebase onto origin/<base>, autoformat (committed as "Format" if it changed
# anything), the project checks over the whole repo, the optional verify command, then tests: the whole suite when
# a changed path matches SHIP_FULL_RE, else only tests related to the changed files. Every failure stops the gate.
# A rebase conflict exits 3 after naming the conflicted files and the base commits touching them (rebase aborted).
# Nothing is pushed. SHIP_FULL_SUITE=1 forces the whole suite.
#
# Usage: scripts/ship-gate.sh <worktree> [verify command]
set -euo pipefail

wt=${1:?usage: scripts/ship-gate.sh <worktree> [verify command]}
verify=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
cd "$wt"   # the worktree's own settings (its ship.local.sh), whatever folder this runs from
source "$here/ship.config.sh"

step() { echo "== $*"; }

step "fetch + rebase onto origin/$SHIP_BASE"
dirty=$(git status --porcelain --untracked-files=no)
if [[ -n $dirty ]]; then
  echo "uncommitted changes in $wt; commit them (a WIP commit is fine) and re-run:" >&2
  echo "$dirty" >&2
  exit 1
fi
git fetch -q origin
before=$(git rev-parse --short HEAD)
if ! out=$(git rebase "origin/$SHIP_BASE" 2>&1); then
  conflicted=$(git diff --name-only --diff-filter=U)
  if [[ -z $conflicted ]]; then
    echo "$out" >&2
    git rebase --abort 2>/dev/null || true
    echo "rebase failed (above), not a conflict" >&2
    exit 1
  fi
  echo "REBASE CONFLICT in $wt" >&2
  base=$(git merge-base "origin/$SHIP_BASE" "$before")
  for f in $conflicted; do
    echo "conflicted: $f" >&2
    git log --format='    %h %an %s' "$base..origin/$SHIP_BASE" -- "$f" >&2
  done
  git rebase --abort
  echo "rebase aborted; rebase by hand, keep the teammates' merged changes and adapt yours, then re-run" >&2
  exit 3
fi
echo "before=$before after=$(git rev-parse --short HEAD)"

if [[ -n $SHIP_FORMAT ]]; then
  step "format: $SHIP_FORMAT"
  bash -c "$SHIP_FORMAT"
  if ! git diff --quiet; then
    git add -u
    git commit --no-verify -qm "Format"
    echo "committed formatting changes"
  fi
fi
for c in "${SHIP_CHECKS[@]}"; do
  step "check: $c"
  bash -c "$c"
done
if [[ -n $verify ]]; then
  step "verify: $verify"
  bash -c "$verify"
fi

step "tests"
changed=$(git diff --name-only "origin/$SHIP_BASE...HEAD")
reason=""
if [[ -n $SHIP_FULL_RE ]]; then reason=$(echo "$changed" | grep -E "$SHIP_FULL_RE" | head -1 || true); fi
if [[ ${SHIP_FULL_SUITE:-} == 1 || -n $reason ]]; then
  echo "full suite (${reason:-SHIP_FULL_SUITE=1})"
  bash -c "$SHIP_TEST_FULL"
elif [[ -n $SHIP_TEST_RELATED ]]; then
  tests=" "
  for f in $changed; do
    if [[ $f =~ $SHIP_TEST_FILE_RE && -f $f && $tests != *" $f "* ]]; then tests="$tests$f "; fi
    if [[ $f =~ $SHIP_SOURCE_RE ]]; then
      stem=$(basename "${f%.*}")
      # shellcheck disable=SC2059
      for t in $(printf "$SHIP_TEST_GLOB" "$stem"); do
        if [[ -f $t && $tests != *" $t "* ]]; then tests="$tests$t "; fi
      done
    fi
  done
  if [[ $tests == " " ]]; then
    echo "tests skipped (nothing forces the suite, no related tests)"
  else
    echo "related tests:$tests"
    # shellcheck disable=SC2086
    bash -c "$SHIP_TEST_RELATED $tests"
  fi
fi

echo "GATE OK  before=$before after=$(git rev-parse --short HEAD)"
