#!/usr/bin/env bash
# Applies the architect's CI-mode output (agents/roles/architect.md, "CI mode") with gh, so the agent never needs a
# write token. Only issues listed in the queue file can be touched, and only these labels can change.
#
# Usage: scripts/triage-apply.sh <triage-actions.json> <queue.txt>
set -euo pipefail
actions=${1:?usage: scripts/triage-apply.sh <actions.json> <queue.txt>}
queue=${2:?usage: scripts/triage-apply.sh <actions.json> <queue.txt>}
allowed_labels=" triage backlog needs-decision blocked "

jq -e 'type == "array"' "$actions" >/dev/null || { echo "$actions is not a JSON array" >&2; exit 1; }
n=$(jq length "$actions")
for ((i = 0; i < n; i++)); do
  a=$(jq -c ".[$i]" "$actions")
  issue=$(jq -r '.issue' <<<"$a")
  if ! grep -qx "$issue" "$queue"; then echo "skip #$issue: not in the queue" >&2; continue; fi
  for l in $(jq -r '(.add_labels // []) + (.remove_labels // []) | .[]' <<<"$a"); do
    if [[ $allowed_labels != *" $l "* ]]; then echo "skip #$issue: label $l not allowed" >&2; continue 2; fi
  done
  if [[ $(jq -r '.body // empty' <<<"$a") ]]; then
    jq -r '.body' <<<"$a" > body.tmp
    gh issue edit "$issue" --body-file body.tmp >/dev/null
  fi
  args=()
  for l in $(jq -r '(.add_labels // [])[]' <<<"$a"); do args+=(--add-label "$l"); done
  for l in $(jq -r '(.remove_labels // [])[]' <<<"$a"); do args+=(--remove-label "$l"); done
  b=$(jq -r '(.blocked_by // []) | join(",")' <<<"$a"); [[ -n $b ]] && args+=(--add-blocked-by "$b")
  s=$(jq -r '(.sub_issues // []) | join(",")' <<<"$a"); [[ -n $s ]] && args+=(--add-sub-issue "$s")
  if (( ${#args[@]} )); then gh issue edit "$issue" "${args[@]}" >/dev/null; fi
  if [[ $(jq -r '.comment // empty' <<<"$a") ]]; then
    jq -r '.comment' <<<"$a" > comment.tmp
    gh issue comment "$issue" --body-file comment.tmp >/dev/null
  fi
  if [[ $(jq -r '.close // false' <<<"$a") == true ]]; then
    gh issue close "$issue" --reason "$(jq -r '.close_reason // "not planned"' <<<"$a")" >/dev/null
  fi
  echo "applied #$issue"
done
rm -f body.tmp comment.tmp
