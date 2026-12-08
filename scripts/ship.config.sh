# Project settings for the ship-* scripts. Sourced by them. No secrets here. Every command runs inside the worktree.
# Monorepo: every check runs per changed component folder through tools/component, which runs that component's own
# toolchain in its own container (docs/testing.md). Nothing runs over the whole repo.

SHIP_BASE=main                                   # integration branch
SHIP_WT_SUFFIX=-wt                               # worktrees live in ../<repo-name><suffix>/<branch>
SHIP_PORT_BASE=8101                              # first port handed to a worktree (parallel dev servers)
SHIP_AUTOMERGE=0                                 # the org ruleset requires one approval on every PR, so
                                                 # ship-pr.sh stops at the open PR
SHIP_DEVIN_REPOS="keboola/components"            # repositories where Devin Review runs on drafts: ready-pr.sh
                                                 # waits for it (docs/adr/0008-devin-review-finds-bugs-bot-approves.md)
SHIP_PUBLIC_REPOS="keboola/components"           # public repositories: ship-pr.sh runs tools/public-check --text
                                                 # on the PR title and body
SHIP_AFTER_RELEASE_LEVEL=error                   # ship-pr.sh: a component PR without the `After release` section
                                                 # stops (error) or only shows (warn); CI has its own level variable
SHIP_MERGE_WAIT_MIN=60                           # minutes merge-pr.sh waits for the merge queue to land a PR

SHIP_SETUP=""                                    # nothing to install: each component builds in its own container
SHIP_FORMAT="tools/component format --changed"   # autofix where a stack has one (ruff on uv components)
SHIP_CHECKS=("bash scripts/agents-md-check.sh AGENTS.md" "tools/public-check" "tools/component cassettes --changed" "tools/component secrets --changed" "tools/component verify --changed")

SHIP_TEST_FULL=""                                # tests run inside `tools/component verify` per component
SHIP_TEST_RELATED=""
SHIP_TEST_GLOB=''
SHIP_TEST_FILE_RE='^$'
SHIP_SOURCE_RE='^$'
SHIP_FULL_RE=''

# The main checkout of the repository in $1 (default: here), also from a linked worktree. For this kit as a
# submodule (public/ of another repository) the git dir is <superproject>/.git/modules/<name>, so its parent is not
# the checkout: core.worktree names it.
ship_main() {
  local common tree
  common=$(git -C "${1:-.}" rev-parse --path-format=absolute --git-common-dir) || return 1
  tree=$(git config --file "$common/config" --get core.worktree 2>/dev/null || true)
  if [[ -n $tree ]]; then (cd "$common" && cd "$tree" && pwd -P); else dirname "$common"; fi
}

# The folder prefix for new worktrees of that main checkout: ../<repo><suffix>/<branch>; for the kit as a submodule
# next to the superproject's own worktrees, as ../<superproject><suffix>/<submodule>-<branch>.
ship_wt_root() {
  local super
  super=$(git -C "$1" rev-parse --show-superproject-working-tree 2>/dev/null || true)
  if [[ -n $super ]]; then
    echo "$(dirname "$super")/$(basename "$super")$SHIP_WT_SUFFIX/$(basename "$1")-"
  else
    echo "$(dirname "$1")/$(basename "$1")$SHIP_WT_SUFFIX/"
  fi
}

# owner/name of the origin of the repository in $1, for GH_REPO: gh must not guess it from the caller's folder.
ship_repo() { git -C "${1:-.}" remote get-url origin | sed -E 's#^(https://github\.com/|git@github\.com:)##; s#\.git$##'; }

# A repository that includes this kit as a submodule (kit in public/) overrides any of
# the settings above in ship.local.sh at its root, e.g. SHIP_SETUP to init the submodule in a fresh worktree.
_ship_local="$(git rev-parse --show-toplevel 2>/dev/null)/ship.local.sh"
if [[ -f $_ship_local ]]; then source "$_ship_local"; fi

# This kit inside another repository: tools/public-check uses that repository's markers unless told otherwise.
if [[ -z ${PUBLIC_CHECK_PATTERNS:-} ]]; then
  _ship_super=$(git -C "$(ship_main 2>/dev/null || echo .)" rev-parse --show-superproject-working-tree 2>/dev/null || true)
  if [[ -n $_ship_super && -f $_ship_super/tools/public-check-patterns.txt ]]; then
    export PUBLIC_CHECK_PATTERNS="$_ship_super/tools/public-check-patterns.txt"
  fi
fi
