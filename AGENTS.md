# AGENTS.md

Entry point for coding agents in `keboola/components`. Read this whole file first; follow its links when your task
touches them.

## 0. Keep this file true

- Missing, wrong or stale information here is a bug: fix it (or the linked doc) in the same PR. Ask the human only
  when the answer changes the outcome; never guess a consequential choice.
- Your change, your update: a change to commands, layout, configuration or contracts updates its section here;
  a new or moved directory updates the [repository map](docs/repo-map.md).
- Keep it lean: a line goes here only if every agent needs it; details go to linked `docs/`
  (`scripts/agents-md-check.sh`: at most 130 lines of at most 120 characters).

## 1. What we build and why

All Keboola components of the Developer Portal vendors `keboola` and `kds-team` (extractors, writers, applications,
processors): about 530 folders, each released on its own. Users are Keboola customers whose configurations run
these components every day, so existing configurations must keep working.

**Guardrails, not instructions.** This file explains *why*. What keeps the repo safe are mechanisms an agent cannot
bypass: the PR-only `main`, the merge queue, required checks, release credentials limited to `main`.
A rule that exists only in a doc is a wish: when you add a rule, add the mechanism. When a mechanism blocks you,
fix the cause or stop and ask; never look for another path.

**Hard rules** (respect them in every change):
1. Backward compatible: never break existing configurations, output tables, state or sync actions of a component.
2. A release needs a human: never change `version` in `component.yml` unless asked ([release](docs/release.md)).
3. `component_config/` is the source for Developer Portal properties; never write an empty `{}` schema.
4. No secrets and no customer data in code, tests, cassettes, logs, PRs or commits.
5. Respect each component's own toolchain; move it toward the target only in a separate PR
   ([standards](docs/component-standards.md)).

Live state: the Developer Portal ([how to read it](docs/developer-portal.md)). It wins over anything in this repo.

## 2. Direction and architecture

Current direction: finish the move into this repo ([migration](docs/migration.md)). Since 2026-11-12 the root CI
publishes from `main` and the old repos are archived ([release](docs/release.md)).
Parts and boundaries: [architecture](docs/architecture.md).
Decisions: [ADRs](docs/adr/README.md); only Accepted ones bind.

A raised `version` merged here reaches the platform for every customer; nothing else deploys these components.

## 3. Working in the team

Full rules: [workflow](docs/workflow.md). The essentials:
- Work comes from Linear or Jira tickets, or a human in chat; no GitHub issues. **Triage a task before you build
  it** (`agents/playbooks/triage.md`) and build only on the verdict Build; follow-ups go into your report.
- One worktree per task from fresh `origin/main` (`scripts/ship-start.sh <branch>`); never work in the main checkout.
- **One component per PR**, with a line under `## Unreleased` in its `CHANGELOG.md` and, in the PR description, a
  section `After release`: what the change does in production once released ([why](docs/release.md#after-release)).
- Adoption into this repo (`monorepo_migration` in `component.yml`) is not your task and never blocks a change or a
  release; with a human, offer to check it, never require it. A PR that checks or fixes an adoption group of a
  folder fills its flag ([adoption flags](docs/migration.md#adoption-flags)).
- Procedures (any agent): [agents/](agents/README.md). Judge a task: `agents/playbooks/triage.md`; ship it:
  `ship-task.md`; clean drift: `upkeep.md`; answer PR feedback: `review-loop.md`; health review of
  one component: `review-component.md`; new component: `new-component.md`. Roles: architect, worker, reviewer.
- **Draft first, finished work only.** After the gate (`scripts/ship-gate.sh`) `scripts/ship-pr.sh` opens the PR as a
  draft. While it is a draft, answer Devin Review (rules: `REVIEW.md`) and your own review (`review-loop.md`) and
  wait for any requested human review.
- Then `scripts/ready-pr.sh <n> <worktree>`: ready for review starts `keboola-pr-reviewer-bot`; never request it by
  hand (after fix commits it has not seen, run the script again: it re-requests the bot). Every PR needs one
  approval (org rule), the bot's or a human's; then `scripts/merge-pr.sh <n> <worktree>` enqueues, waits and cleans
  up. Release only when asked.
- Team members get the team's private agent instructions (testing, secrets, contacts) through a session-start hook
  ([how](agents/README.md#private-instructions-component-factory-members)).
- Humans do not read the code: in chat say what a change brings, not file or function names; full PR/ticket URLs.
- Everything you write is a proposal; a decision is recorded only when a human confirms it (an Accepted ADR).

## 4. Run and check

```bash
tools/component info <folder>       # stack profile, the exact commands and the test access of this folder
tools/component verify <folder>     # the component's own lint + tests, in its own container (or --changed)
tools/component format --changed    # autofix where the stack has one (ruff on uv components)
tools/component audit <folder>      # score against the target standard
tools/component cassettes <folder>  # check VCR recordings for secrets and personal data (the gate runs it)
tools/component record <folder> [scaffolder args]   # record VCR cases in the component's test image
tools/component secret-sources check|backup|set|restore|list <folder>   # CI secrets: sources in 1Password
tools/component test-tag            # image tag to test this branch in the platform (runtime.tag)
tools/component copy <folder>       # Features table and README layout (ADR-0007); --draft drafts the table
scripts/ship-gate.sh <worktree> '<verify command>'   # gate before a PR
```

Docker is required (most components test in their container). Secrets only in `.env` or `data/config.json` of a
component, never committed. What to run after which change: [testing](docs/testing.md).
Before you change a component, know how the change is validated: the `tests:` line of `tools/component info`
and [test access](docs/testing.md#test-access) (how to read it, reminders, missing access, autonomous work).
Root CI (`ci`, `test-image`, `publish`, `drift`): the steps live once in `keboola/component-ci` (`monorepo-*.yml`)
for this repo and the private one. Change them there; a tool they need lands here first
([release](docs/release.md#where-the-workflows-live)).

## 5. Repository map

`components/<folder>/` one component each, with `component.yml` (version, apps) and `CHANGELOG.md`;
`tools/` runners; `scripts/` and `agents/` the workflow; `docs/` the rules. Details: [repository map](docs/repo-map.md).
Find a component by its app ID: `grep -l "<app-id>" components/*/component.yml`; never guess from the folder name.

## 6. Conventions

- Python components: [developing Python](docs/developing-python.md) and [platform basics](docs/platform-basics.md)
  define how we build; [testing](docs/testing.md) how we test.
  Review a change: `agents/roles/reviewer.md`; configuration form: [config UI](docs/config-ui.md).
- Configuration: typed, fail fast on missing required values; user-fixable problems raise `UserException`.
- Developer Portal: change properties in `component_config/`, not in the portal; diff the repo against the portal
  before you claim a component has no schema; the portal may hold a newer one
  ([developer portal](docs/developer-portal.md)).
- Component descriptions and READMEs: one fixed layout with a Features table ([component copy](docs/component-copy.md)).
- Decisions get an ADR in the same PR (`scripts/next-adr.sh` gives the number).
- Tests: only what is necessary; verify by running the real thing; HTTP APIs through VCR cassettes, not mocks.
- Measure, do not estimate: build time, image size, job runtime when relevant.

## 7. Extending

- **New component:** `tools/component new <folder> --app <vendor>.<app-id> --type <type>` copies
  `templates/python-component/` to the target standard (naming: [migration](docs/migration.md)), `version: 0.0.0`;
  whole path from idea to reviewed component: `agents/playbooks/new-component.md`.
- **Upgrade a component** (uv, ruff, Python 3.14, tests): `tools/component upgrade <folder>` (`--dry-run` first);
  one PR per component, audit score must rise.
- **Tests with recorded HTTP:** `agents/playbooks/vcr-tests.md`.
- **CI secrets of a folder into 1Password, or renewing one:** `agents/playbooks/move-ci-secrets.md`.
- **Wrong verify command detected:** set `commands.verify` in that folder's `component.yml`.
