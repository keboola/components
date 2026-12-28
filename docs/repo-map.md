# Repository map

One line per directory: what it does. Updated in the same PR as the directory.

| Path | What |
|---|---|
| `components/<folder>/` | one component per folder (one or more Dev Portal apps); its own code, tests, `Dockerfile` |
| `components/<folder>/component.yml` | release metadata: version, release kind, apps ([release](release.md)) |
| `REVIEW.md` | what automated PR reviewers (Devin Review) report as a bug or a suggestion ([ADR-0008](adr/0008-devin-review-finds-bugs-bot-approves.md)) |
| `catalog.json` | migration record: folder -> source repo, commit, app IDs ([migration](migration.md)) |
| `tools/component` | runs a component's own checks, audit (with schema checks), `secrets` check, test-image tag, `new`, `upgrade`, `cassettes`, `api-versions`, `secret-sources`, `metrics` ([testing](testing.md), [metrics](metrics.md)) |
| `tools/release` | steps of the root CI (`ci-plan`, `ci-check`), the test images (`image-plan`), the publish job ([release](release.md)), the portal-to-repo description copy (`portal-copy`) and the link check (`links-check`, [Developer Portal](developer-portal.md)) |
| `tools/portal_links.py` | the rule behind `links-check`: no Developer Portal link to an archived old repo or a missing path ([Developer Portal](developer-portal.md#links)) |
| `tools/cassette_check.py` | the recordings check behind `tools/component cassettes` |
| `tools/diff_secrets.py` | the secret scan of added lines behind `tools/component secrets` ([testing](testing.md#secret-scan-of-added-lines)) |
| `tools/secret_sources.py` | copies CI secrets from 1Password into `ci-<folder>`, backs them up and restores them, behind `tools/component secret-sources` ([testing](testing.md#where-ci-secrets-come-from-cisecret_sources)) |
| `tools/metrics.py` | one data point of the repo's health (counts only) behind `tools/component metrics` ([metrics](metrics.md)) |
| `tools/tests/` | tests of the kit's tools (`uvx pytest tools/tests`; CI runs them) |
| `tools/api-versions/` | vendor API versions each component watches ([api versions](api-versions.md)) |
| `templates/python-component/` | the target-standard Python component; `tools/component new` copies it |
| `scripts/` | workflow scripts (ship-*, ready-pr, devin-status, merge-pr, next-adr, agents-md-check, sync-agent-adapters, link-agent-adapters) |
| `agents/` | tool-neutral roles (architect, worker, reviewer) and playbooks (triage, ship-task, upkeep, vcr-tests, review-loop, review-component, new-component, why-this-code, move-ci-secrets) |
| `.claude/`, `.codex/`, `.agents/` | generated tool adapters (`scripts/sync-agent-adapters.sh`); do not edit |
| `.claude/settings.json`, `.claude/hooks/` | the session-start hook that loads the private instructions ([agents](../agents/README.md#private-instructions-component-factory-members)) |
| `.github/` | temporary per-component test workflows until root CI exists |
| `.github/CODEOWNERS` | code owners; none yet, later only high-risk components, where code-owner review will be required |
| `docs/` | architecture, ADRs, workflow, testing, release, standards, migration, platform basics, developing Python, config UI, Developer Portal, metrics |
