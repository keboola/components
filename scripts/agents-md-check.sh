#!/usr/bin/env bash
# Mechanical check of AGENTS.md: at most AGENTS_MAX_LINES lines of at most AGENTS_MAX_COLS characters (URL-only
# overflow allowed), and every relative link points to an existing file. Use in pre-commit and in /upkeep.
#
# Usage: scripts/agents-md-check.sh [file]     exit 1 lists every problem
set -euo pipefail
f=${1:-AGENTS.md}
max_lines=${AGENTS_MAX_LINES:-130}
max_cols=${AGENTS_MAX_COLS:-120}
dir=$(dirname "$f")
rc=0
n=$(wc -l < "$f")
if (( n > max_lines )); then echo "$f: $n lines (budget $max_lines): move details to a linked doc"; rc=1; fi
awk -v m="$max_cols" -v f="$f" '{ s=$0; gsub(/\(https?:[^)]*\)|https?:[^ )]*/, "", s); if (length(s) > m) printf "%s:%d: %d characters (max %d)\n", f, NR, length(s), m }' "$f" | grep . && rc=1
while read -r link; do
  target=${link%%#*}
  [[ -z $target ]] && continue
  if [[ ! -e $dir/$target ]]; then echo "$f: broken link $link"; rc=1; fi
done < <(grep -oE '\]\([^)]+\)' "$f" | sed -E 's/^\]\((.*)\)$/\1/' | grep -vE '^(https?:|mailto:|#)' || true)
exit $rc
