# Project settings for the ship-* scripts. Sourced by them. No secrets here. Every command runs inside the worktree.
# Monorepo: every check runs per changed component folder through tools/component, which runs that component's own
# toolchain in its own container (docs/testing.md). Nothing runs over the whole repo.

SHIP_BASE=main                                   # integration branch
SHIP_WT_SUFFIX=-wt                               # worktrees live in ../<repo-name><suffix>/<issue>-<slug>
SHIP_PORT_BASE=8101                              # first port handed to a worktree (parallel dev servers)
SHIP_AUTOMERGE=0                                 # the org ruleset requires a human approval on every PR, so
                                                 # ship-pr.sh stops at the open PR
SHIP_MERGE_WAIT_MIN=60                           # minutes merge-pr.sh waits for the merge queue to land a PR

SHIP_SETUP=""                                    # nothing to install: each component builds in its own container
SHIP_FORMAT="tools/component format --changed"   # autofix where a stack has one (ruff on uv components)
SHIP_CHECKS=("bash scripts/agents-md-check.sh AGENTS.md" "tools/public-check" "tools/component cassettes --changed" "tools/component compat --changed" "tools/component verify --changed")

SHIP_TEST_FULL=""                                # tests run inside `tools/component verify` per component
SHIP_TEST_RELATED=""
SHIP_TEST_GLOB=''
SHIP_TEST_FILE_RE='^$'
SHIP_SOURCE_RE='^$'
SHIP_FULL_RE=''

# Staleness of approved issues (scripts/triage-stale.sh). Counted since the triage fingerprint in the issue body.
TRIAGE_PATH_COMMITS=3    # commits on origin/<base> touching the issue's paths
TRIAGE_MERGES=50         # first-parent commits (merges) on origin/<base>; safety net scaled by team speed
TRIAGE_DAYS=${TRIAGE_DAYS:-30}  # calendar days; safety net for quiet repos

# A repository that includes this kit as a submodule (kit in public/) overrides any of
# the settings above in ship.local.sh at its root, e.g. SHIP_SETUP to init the submodule in a fresh worktree.
_ship_local="$(git rev-parse --show-toplevel 2>/dev/null)/ship.local.sh"
if [[ -f $_ship_local ]]; then source "$_ship_local"; fi
