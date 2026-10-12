# ADR-0003: The CF kit moves into this repo: inventory, target map and public/internal split

- **Status:** Accepted (by the repo owner in chat, 2026-10-12: "ship all the new issues")
- **Date:** 2026-10-12
- **Issue / PR:** #9 (epic #3)
- **Supersedes:** none

## Context

The CF kit (`keboola/cf-claude-code-kit`, private; plugins `component-developer` and `cf-helper`) holds our
knowledge of how to build, test, review and release components. It lives only in a plugin on developer machines, so
others cannot use or improve it, and [AGENTS.md](../../AGENTS.md) and [standards](../component-standards.md)
already point at plugin skills as the source of truth. Many skills are months old (the five largest are 300 to 520
lines each). This repo will be public and the kit is private, so every piece needs an audience decision before it
moves.

Inventoried: kit commit `12c37cd` (`origin/main`, 2026-10-12), read with `git show` and `git ls-tree` without
changing any checkout. Later kit changes are not covered; a wave spec must diff the kit again before it moves an item.

Evidence used: the kit's file tree and each item's frontmatter and size; the `evals/` directory, which exists only
for `component-dev-portal`, `component-fix-pr-comments`, `component-get-started` and `triage-ticket` (the other items have no eval,
so their verdicts rest on reading them, not on measured behavior); what `tools/component` already does (`verify`,
`format`, `audit`, `test-tag`) and the existing roles and playbooks in `agents/`. No session mining was run.

## Decision

Move the reusable knowledge into this repo in three waves, rewriting each piece as it moves (never copying). Prefer
a mechanism over prose, in this order: a check in `tools/component` or CI, a template, a scaffold command, then a
playbook or doc. This follows the guardrails principle in AGENTS.md section 1.

**Audience rule (binding):** public only if Keboola already publishes it (developers.keboola.com,
help.keboola.com) or it is our own coding standard; platform internals go to the private repo under
`docs/internal/`; personal and team-ops tools stay in the plugin. Public docs link to the published pages instead
of restating them. Internal items are described here only generically; their details stay in the kit.

`ste-writing` (a `cf-helper` writing-style skill) stays in the plugin and is not a row below.

**Waves** (from the epic): 1 = platform basics, standards and templates, develop, test and VCR; 2 = configuration
UI and schemas, Developer Portal, review, new-component flow; 3 = debugging and failure-notification flows. Wave 3
items act on Linear, Slack and Datadog; whether the issue tracker is GitHub or Linear is open in #8, so those
wave 3 items depend on #8 and must not start before it is decided (`api-version-check` only for its alert-ticket part). "n/a" means the item has no wave because it
stays in the plugin.

**Verdicts:** `move` (rewritten, same purpose), `merge into X`, `check` or `tool` (becomes a mechanism), `drop`
(redundant wrapper), `stays` (stays in the plugin).

Target paths below are proposals for the wave specs: `agents/roles/`, `agents/playbooks/`, `docs/`, `templates/`
(new), `tools/component`, `docs/internal/` (private repo).

### Inventory: `component-developer` skills (21)

| Item | Does | Verdict | Audience | Target | Wave |
|---|---|---|---|---|---|
| `component-build-ui` (skill) | Config schemas, conditional fields, UI elements, sync actions, schema tests | move; schema lint becomes a check in `audit` | public (schema format is published; our UI conventions are our standard) | `docs/config-ui.md`, check in `tools/component audit` | 2 |
| `component-checklist-review` (skill) | Whole-component completeness and health audit, 520 lines | check: the measurable items go into `audit`, the judgment items into the review playbook | public | `tools/component audit`, `agents/playbooks/review-component.md` | 2 |
| `component-debug` (skill) | Debug a failing component using job inspection, logs, tickets and Slack | move; depends on #8 | internal (acts on internal log and ticket systems) | `docs/internal/debugging.md`, `agents/playbooks/debug-failure.md` | 3 |
| `component-defaults` (skill) | Canonical Dockerfile, pyproject, CI, compose, pre-commit and configuration templates | tool: becomes the templates and the scaffold source | public (our coding standard) | `templates/python-component/` | 1 |
| `component-dev-portal` (skill) | Portal model, property catalog, CI sync boundary, "never blind-write" rule; has evals | move; the public model and rules go in docs, the internal part is how portal ownership is assigned and how credentials are handled | public, with an internal part | `docs/developer-portal.md`, `docs/internal/developer-portal.md` | 2 |
| `component-develop` (skill) | Ongoing feature work on Python components: API client split, incremental loads, quality | move; merge in `component-builder` | public (our coding standard) | `docs/developing-python.md`, `agents/roles/worker.md` | 1 |
| `component-factory` (skill) | Conductor for an end-to-end new-component build in 8 phases with quality gates | merge into one new-component playbook with `component-plan-new` | public | `agents/playbooks/new-component.md` | 2 |
| `component-fix-pr-comments` (skill) | Fetch review threads and the review summary, fix or flag each; has evals | merge into the review-loop playbook with `babysit-pr` | public | `agents/playbooks/review-loop.md` | 2 |
| `component-from-script` (skill) | Turn an existing script into a runnable component for non-developers | stays; revisit after the scaffold command exists | plugin (team-ops audience, non-developers) | n/a | n/a |
| `component-get-started` (skill) | Mandatory scaffold flow: cookiecutter, post-template cleanup, first commit; has trigger evals | tool: a scaffold command (`tools/component new`) plus the template | public (our coding standard) | `tools/component`, `templates/python-component/`, `docs/component-standards.md` | 1 |
| `component-migrate-uv` (skill) | Migrate a Python component to uv, deterministic deps and ruff | tool: an upgrade verb that raises the audit score | public (our coding standard) | `tools/component` (upgrade verb), `docs/component-standards.md` | 1 |
| `component-notification-fix` (skill) | From one failure alert, root-cause and fix autonomously | move; depends on #8 | internal (acts on internal chat and monitoring) | `docs/internal/notification-fix.md` | 3 |
| `component-plan-new` (skill) | Research and design a new component before coding | merge into `component-factory` playbook | public | `agents/playbooks/new-component.md` | 2 |
| `component-review-pr` (skill) | Fast review of a diff: correctness, backward compatibility, leaked secrets | merge into the existing reviewer role; secret and compatibility checks become CI checks where mechanical | public | `agents/roles/reviewer.md`, CI check | 2 |
| `component-standardize` (skill) | Align an existing component to team standards (ruff, ty, pre-commit, CI, portal metadata) | tool: audit plus ratchet and the upgrade verb; merge with `component-migrate-uv` | public (our coding standard) | `tools/component audit`/`format`, `docs/component-standards.md` | 1 |
| `component-test` (skill) | Write and maintain tests: datadir, unit, mock, VCR | move; merge in `tester` and the VCR agents | public (our coding standard) | `docs/testing.md`, `agents/playbooks/vcr-tests.md` | 1 |
| `component-why` (skill) | Find why code is shaped this way: blame, PRs, then ticket and chat history | move; the git and PR part is public, the ticket and chat part depends on #8 | public (git and PR part only) | `agents/playbooks/why-this-code.md` | 3 |
| `keboola-context` (skill) | Platform context: how a component runs, config rows, state, exit codes, data types, bucket and encryption notes | move; link to developers.keboola.com instead of restating; the internal part is platform behavior that is not in the published docs (operational and telemetry details) | public, with an internal part | `docs/platform-basics.md`, `docs/internal/platform-internals.md` | 1 |
| `release-regression-watch` (skill) | After a release, flags configs that ran fine before and fail on the new tag, from production logs on all stacks, on a scheduled loop | move; depends on #8 for notifications | internal (acts on internal monitoring and production job logs) | `docs/internal/release-watch.md`, `agents/playbooks/release-watch.md` | 3 |
| `second-opinion` (skill) | Second opinion from another model CLI | stays (personal tooling, needs local CLIs) | plugin | n/a | n/a |
| `ticket-factory` (skill) | Ticket to reviewed PR, from Linear or Jira | stays until #8 is decided; then replaced by the `ship-issue` playbook if GitHub issues win | plugin (acts on the team tracker) | n/a (revisit with #8) | 3 |

### Inventory: `component-developer` agents (7)

| Item | Does | Verdict | Audience | Target | Wave |
|---|---|---|---|---|---|
| `comment-pruner` (agent) | Fresh-context reviewer that removes redundant comments | merge into the reviewer role as a review rule | public (our coding standard) | `agents/roles/reviewer.md` | 2 |
| `component-builder` (agent) | Implements and extends components (same content as `component-develop`) | merge into `component-develop` | public | `docs/developing-python.md`, `agents/roles/worker.md` | 1 |
| `tester` (agent) | Writes and maintains tests (same content as `component-test`) | merge into `component-test` | public | `docs/testing.md` | 1 |
| `ui-developer` (agent) | Schema and UI work (same content as `component-build-ui`) | merge into `component-build-ui` | public | `docs/config-ui.md` | 2 |
| `vcr-cassette-validator` (agent) | Gate before commit: no secrets, no customer or personal data in cassettes and outputs | check: a cassette scan in `tools/component` and CI, because hard rule 4 must not depend on an agent remembering | public (our coding standard) | `tools/component` (cassette check), CI | 1 |
| `vcr-recorder` (agent) | Records cassettes only through the `keboola.datadirtest` scaffolder, with no write tools | merge into the VCR playbook; keep the "only the scaffolder records" rule | public | `agents/playbooks/vcr-tests.md` | 1 |
| `vcr-test-preparer` (agent) | Prepares VCR test configs and sanitizers without running them | merge into the VCR playbook | public | `agents/playbooks/vcr-tests.md` | 1 |

### Inventory: `component-developer` commands (9)

Commands are entry points. Most are thin wrappers over a skill; in this repo the entry point is the playbook or
tool, so wrappers are dropped.

| Item | Does | Verdict | Audience | Target | Wave |
|---|---|---|---|---|---|
| `babysit-pr` (command) | Loop review, verify and fix with Copilot until the PR is clean | move as the review-loop playbook; merge with `component-fix-pr-comments` | public | `agents/playbooks/review-loop.md` | 2 |
| `checklist-review` (command) | Wrapper for `component-checklist-review` | drop (wrapper); body covered by the audit check and review playbook | public | `tools/component audit` | 2 |
| `component-factory` (command) | Wrapper that starts the new-component conductor | drop (wrapper); the playbook is the entry point | public | `agents/playbooks/new-component.md` | 2 |
| `component-from-script` (command) | Wrapper for `component-from-script` | stays with its skill | plugin | n/a | n/a |
| `generate-vcr-tests` (command) | Set up VCR tests, or a regression test from a platform debug job | merge into the VCR playbook | public | `agents/playbooks/vcr-tests.md` | 1 |
| `no-comments` (command) | Wrapper that runs `comment-pruner` on the change | drop (wrapper); the rule lives in the reviewer role | public | `agents/roles/reviewer.md` | 2 |
| `review` (command) | Wrapper for fast review of a diff | drop (wrapper); the reviewer role is the entry point | public | `agents/roles/reviewer.md` | 2 |
| `release-watch` (command) | Wrapper that starts `release-regression-watch` with a component and tag | drop (wrapper); the playbook is the entry point | internal | `agents/playbooks/release-watch.md` | 3 |
| `second-opinion` (command) | Wrapper for the `second-opinion` skill | stays with its skill | plugin | n/a | n/a |

### Inventory: `cf-helper` skills (9)

| Item | Does | Verdict | Audience | Target | Wave |
|---|---|---|---|---|---|
| `api-version-check` (skill) | Checks whether the third-party API versions a component calls are still supported by the vendor, derived from its source on each run | tool: a `tools/component` verb, because component sources will live in this repo; vendor deprecation data is public, so the per-component data moves with it after a review of each file (some point to personal repos); the part that files a tracker ticket on an alert depends on #8; scheduled last | public | `tools/component` (api-versions verb) | 3 |
| `five-fifteen` (skill) | Weekly team update from tracker, GitHub and chat activity | stays (team-ops) | plugin | n/a | n/a |
| `health-check` (skill) | Validates plugin and marketplace structure | stays (concerns the plugin itself) | plugin | n/a | n/a |
| `mine-sessions` (skill) | Mines past session transcripts for kit improvements | stays (personal transcripts); its output now becomes issues or PRs against this repo | plugin | n/a | n/a |
| `oauth-management` (skill) | Create or patch OAuth consumer configurations in the platform | stays: it needs privileged platform credentials, and the guardrails principle says credentials stay with CI or a human, so no agent-facing doc here | plugin | n/a | n/a |
| `reflect-finding` (skill) | Codify one finding into the right skill or doc | stays; retarget it to propose a PR against this repo once the docs have moved | plugin | n/a | n/a |
| `setup` (skill) | Configure a developer machine to the CF team standard | stays (personal environment) | plugin | n/a | n/a |
| `standup-daily` (skill) | Daily standup from tracker, GitHub, chat and sessions | stays (personal and team-ops) | plugin | n/a | n/a |
| `triage-ticket` (skill) | Product-minded evaluation of a ticket before building | stays; overlaps the architect role, revisit with #8 | plugin | n/a | n/a |

Totals: 46 rows (21 skills, 7 agents, 9 commands, 9 `cf-helper` skills). Wave 1: 13, wave 2: 14, wave 3: 7
(including `ticket-factory`, which stays until #8), n/a: 12. The `cf-helper` command `check-api-versions` is out of
scope, like the other `cf-helper` commands.

### Mechanisms this creates

- `tools/component audit`: add schema lint (`component-build-ui`) and the measurable `component-checklist-review`
  items; keep the "ratchet, never regress" rule enforced by `ci-ok`.
- `tools/component` cassette check and CI: replaces `vcr-cassette-validator` for secrets and personal data.
- `tools/component new` plus `templates/python-component/`: replaces `component-get-started` and
  `component-defaults`; the template is the source of truth that [standards](../component-standards.md) names today.
- `tools/component` upgrade verb: replaces `component-migrate-uv` and most of `component-standardize`.
- Every moved doc is wired into AGENTS.md and the repo map in the same PR as the move.

## Considered and rejected

- **Keep everything in the plugin:** the status quo. Only machines with the plugin installed benefit, changes are
  not reviewed in a PR, and the standards in this repo would keep pointing outside it, which breaks the rule that
  the repo carries its own rules.
- **Copy the skills verbatim:** fast, but it moves months-old text, keeps 300-line skills that agents skim, and
  duplicates content (`component-builder` and `component-develop`, `tester` and `component-test`, `ui-developer`
  and `component-build-ui` are near copies). The epic asks for a rewrite.
- **A separate kit repo or git submodule:** keeps two places to update and a pin to keep in sync; agents in this
  repo would still need a checkout step. A public kit repo would also need its own audience review.
- **A versioned package (pip, npm or a plugin release) holding the docs:** a release cycle for text, and no PR
  review next to the code that the text describes. Templates are the one case where versioning matters; they live
  in `templates/` and are versioned by this repo.
- **Move everything public, internals included:** the repo will be public; platform internals, credentials
  handling and monitoring details must not be published. Rejected by the audience rule.
- **Move everything to the private repo:** hides rules that are already published or are our coding standard, and
  blocks outside contributors from improving them.
- **Port the commands as they are:** wrappers add a second entry point per skill. This repo already has a
  playbook and role per job, so wrappers are dropped.

## Consequences

Easier: one reviewed place for how we build, test, review and release components; agents in this repo stop
depending on a plugin; rules that can be checked become checks.

Harder: 13 items are rewritten in wave 1 alone, and wave 3 now holds 7 items. Items marked "with
an internal part" need a split and a check that nothing internal leaks into public files (slice S2). Wave 3 is
blocked on #8, except the vendor-data check of `api-version-check`. The plugin keeps 13 items, so `AGENTS.md` section 6 and 7 and [standards](../component-standards.md)
must change from "the plugin defines it" to links into this repo as each wave lands. Estimates: none measured.
