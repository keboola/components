# Repository map

One line per directory: what it does. Updated in the same PR as the directory.

| Path | What |
|---|---|
| `components/<folder>/` | one component per folder (one or more Dev Portal apps); its own code, tests, `Dockerfile` |
| `components/<folder>/component.yml` | release metadata: version, release kind, apps ([release](release.md)) |
| `catalog.json` | migration record: folder -> source repo, commit, app IDs ([migration](migration.md)) |
| `tools/component` | runs a component's own checks, audit (with schema checks), `compat` gate, test-image tag, `new`, `upgrade`, `cassettes`, `api-versions` ([testing](testing.md)) |
| `tools/release` | live Developer Portal against this repo: drift, version sync, catch-up import, archive plan, release credentials ([release](release.md)) |
| `tools/cassette_check.py` | the recordings check behind `tools/component cassettes` |
| `tools/api-versions/` | vendor API versions each component watches ([api versions](api-versions.md)) |
| `templates/python-component/` | the target-standard Python component; `tools/component new` copies it |
| `scripts/` | workflow scripts (ship-*, merge-pr, next-adr, agents-md-check, sync-agent-adapters, link-agent-adapters) |
| `agents/` | tool-neutral roles (architect, worker, reviewer) and playbooks (triage, ship-task, upkeep, vcr-tests, review-loop, review-component, new-component, why-this-code) |
| `.claude/`, `.codex/`, `.agents/` | generated tool adapters (`scripts/sync-agent-adapters.sh`); do not edit |
| `.github/` | temporary per-component test workflows until root CI exists |
| `docs/` | architecture, ADRs, workflow, testing, release, standards, migration, platform basics, developing Python, config UI, Developer Portal |
