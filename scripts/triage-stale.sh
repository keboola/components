#!/usr/bin/env bash
# Checks whether a `backlog` issue went stale since the architect approved it. Reads the fingerprint the architect
# leaves in the issue body:
#   <!-- triage
#   sha: <origin/base sha at triage>
#   at: <ISO time>
#   paths: <comma-separated files/dirs>
#   adrs: <comma-separated ADR numbers>
#   -->
# Triggers (thresholds in ship.config.sh): commits touching the paths, ADRs it relies on superseded or ADRs added
# since then that mention its paths, merges on the base branch, calendar days. No LLM involved.
#
# Usage: scripts/triage-stale.sh <issue>        exit 0 = fresh, 1 = stale (reasons on stdout), 2 = no fingerprint
#        scripts/triage-stale.sh --backlog      checks every open `backlog` issue, prints "<n> STALE|fresh|NO-FINGERPRINT"
#        add --relabel to move stale issues back to `triage` with a comment naming the reasons
set -euo pipefail

source "$(dirname "$0")/ship.config.sh"
relabel=0
args=()
for a in "$@"; do if [[ $a == --relabel ]]; then relabel=1; else args+=("$a"); fi; done
target=${args[0]:?usage: scripts/triage-stale.sh <issue>|--backlog [--relabel]}
root=$(git rev-parse --show-toplevel)
git -C "$root" fetch -q origin "$SHIP_BASE"
base="origin/$SHIP_BASE"

field() { sed -n "/<!-- triage/,/-->/p" <<<"$1" | sed -nE "s/^$2:[[:space:]]*//p" | head -1; }

check() {
  local n=$1 body sha at paths adrs reasons=()
  body=$(gh issue view "$n" --json body --jq .body)
  sha=$(field "$body" sha); at=$(field "$body" at); paths=$(field "$body" paths); adrs=$(field "$body" adrs)
  if [[ -z $sha ]] || ! git -C "$root" cat-file -e "$sha^{commit}" 2>/dev/null; then return 2; fi

  if [[ -n $paths ]]; then
    IFS=', ' read -ra p <<<"$paths"
    local c
    c=$(git -C "$root" rev-list --count "$sha..$base" -- "${p[@]}")
    if (( c >= TRIAGE_PATH_COMMITS )); then reasons+=("$c commits touched its paths since $sha"); fi
    local new_adrs
    new_adrs=$(git -C "$root" diff --name-only --diff-filter=A "$sha" "$base" -- docs/adr/ || true)
    for f in $new_adrs; do
      for q in "${p[@]}"; do
        if git -C "$root" show "$base:$f" | grep -qF "$q"; then reasons+=("new ADR $f mentions $q"); break; fi
      done
    done
  fi
  if [[ -n $adrs ]]; then
    IFS=', ' read -ra a <<<"$adrs"
    for num in "${a[@]}"; do
      local f
      f=$(git -C "$root" ls-tree --name-only "$base" docs/adr/ | grep -E "/$(printf '%04d' "$((10#$num))")-" | head -1 || true)
      if [[ -z $f ]]; then reasons+=("ADR $num no longer exists"); continue; fi
      if git -C "$root" show "$base:$f" | grep -qiE 'status:.*superseded'; then reasons+=("ADR $num is superseded"); fi
    done
  fi
  local m
  m=$(git -C "$root" rev-list --count --first-parent "$sha..$base")
  if (( m >= TRIAGE_MERGES )); then reasons+=("$m merges on $SHIP_BASE since triage"); fi
  if [[ -n $at ]]; then
    local at_epoch
    at_epoch=$(python3 -c 'import sys,datetime; print(int(datetime.datetime.fromisoformat(sys.argv[1].replace("Z","+00:00")).timestamp()))' "$at" 2>/dev/null) || at_epoch=""
    if [[ -z $at_epoch ]]; then
      echo "warning: issue $n: cannot parse fingerprint time '$at', skipping the days trigger" >&2
    else
      local days=$(( ( $(date +%s) - at_epoch ) / 86400 ))
      if (( days >= TRIAGE_DAYS )); then reasons+=("triaged $days days ago"); fi
    fi
  fi

  if (( ${#reasons[@]} == 0 )); then return 0; fi
  printf '%s\n' "${reasons[@]}"
  if (( relabel )); then
    gh issue edit "$n" --remove-label backlog --add-label triage >/dev/null
    gh issue comment "$n" --body "Back to triage, the approved spec may be stale: $(IFS=';'; echo "${reasons[*]}")." >/dev/null
  fi
  return 1
}

if [[ $target == --backlog ]]; then
  for n in $(gh issue list --state open --label backlog --limit 500 --json number --jq '.[].number'); do
    set +e; out=$(check "$n"); rc=$?; set -e
    case $rc in 0) echo "$n fresh";; 1) echo "$n STALE: $(tr '\n' ';' <<<"$out")";; *) echo "$n NO-FINGERPRINT";; esac
  done
else
  check "$target"
fi
