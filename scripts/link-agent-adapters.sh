#!/usr/bin/env bash
# For a repository that includes this kit as the submodule public/: links each generated tool adapter of the kit
# (roles and playbooks in .claude/, .agents/, .codex/) into the same place at the repository root, one symlink per
# item. Real files and folders there are the repository's own adapters and are never touched, so a repository can
# add its own roles and playbooks next to the links. Links into public/ whose target is gone are removed.
#
# Usage (from the repository root):
#   public/scripts/link-agent-adapters.sh           create and prune the links; commit the result
#   public/scripts/link-agent-adapters.sh --check   exit 1 when public/ is not at the newest origin/main of the kit,
#                                                    or a link is missing, dangling or would be created
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
[[ -d public/.git || -f public/.git ]] || { echo "public/ is not initialized: git submodule update --init --remote" >&2; exit 1; }

check=0
[[ ${1:-} == --check ]] && check=1
problems=0
note() { echo "$*" >&2; problems=$((problems + 1)); }

if (( check )); then
  # The kit has no pin here: public/ follows the kit's main (.gitmodules branch = main, update with --remote).
  git -C public fetch -q origin main
  if [[ $(git -C public rev-parse HEAD) != $(git -C public rev-parse FETCH_HEAD) ]]; then
    note "public/ is not at the newest kit main: git submodule update --init --remote public"
  fi
fi

# <adapter dir> <glob of items>: files for roles, folders for playbooks.
specs=(".claude/agents *.md" ".codex/agents *.toml" ".claude/skills *" ".agents/skills *")
for spec in "${specs[@]}"; do
  read -r dir glob <<< "$spec"
  up=$(sed -E 's#[^/]+#..#g' <<< "$dir")   # .claude/agents -> ../..
  for src in public/$dir/$glob; do
    [[ -e $src ]] || continue
    name=$(basename "$src")
    [[ $name == team-* ]] && continue   # team-pack skills, linked per checkout by .claude/hooks/team-pack.py
    dst="$dir/$name"
    want="$up/public/$dir/$name"
    if [[ -L $dst ]]; then
      [[ $(readlink "$dst") == "$want" ]] && continue
      if (( check )); then note "wrong link: $dst -> $(readlink "$dst") (want $want)"; continue; fi
      rm "$dst"
    elif [[ -e $dst ]]; then
      echo "kept: $dst is this repository's own adapter; the kit's $name is not linked" >&2
      continue
    fi
    if (( check )); then note "missing link: $dst -> $want"; continue; fi
    mkdir -p "$dir"
    ln -s "$want" "$dst"
    echo "linked $dst"
  done
  # Prune links into public/ whose target no longer exists (a renamed or removed kit item).
  for dst in "$dir"/*; do
    [[ -L $dst ]] || continue
    [[ $(readlink "$dst") == */public/* ]] || continue
    [[ -e $dst ]] && continue
    if (( check )); then note "dangling link: $dst -> $(readlink "$dst")"; continue; fi
    rm "$dst"
    echo "removed dangling $dst"
  done
done

if (( check && problems )); then
  echo "$problems problem(s); fix with: git submodule update --init --remote public && public/scripts/link-agent-adapters.sh" >&2
  exit 1
fi
(( check )) && echo "agent adapters OK: public/ at the newest kit main, links complete"
exit 0
