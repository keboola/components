# Repository map

One line per directory: what it does. Updated in the same PR as the directory.

| Path | What |
|---|---|
| `components/<folder>/` | one component per folder (one or more Dev Portal apps); its own code, tests, `Dockerfile` |
| `components/<folder>/component.yml` | release metadata: version, release kind, apps ([release](release.md)) |
| `catalog.json` | migration record: folder -> source repo, commit, app IDs ([migration](migration.md)) |
| `tools/component` | runs a component's own checks, audit, test-image tag ([testing](testing.md)) |
| `scripts/` | workflow scripts (ship-*, merge-pr, triage-stale, next-adr, agents-md-check, setup-labels) |
| `agents/` | tool-neutral roles (architect, worker, reviewer) and playbooks (ship-issue, triage, upkeep) |
| `.claude/`, `.codex/`, `.agents/` | generated tool adapters (`scripts/sync-agent-adapters.sh`); do not edit |
| `.github/` | review bot, triage, issue template, CODEOWNERS |
| `docs/` | architecture, ADRs, workflow, testing, release, standards, migration |
