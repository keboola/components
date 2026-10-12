# Release model

Status: `component.yml`, PR-only `main`, the merge queue, the release environments and CODEOWNERS are active.
The root CI (`ci-ok`), test images, the publish job, the rollback workflow and the drift check are **planned**
(see the open issues). Until a component's CI moves here, its old repo still deploys it.

Same idea as the Airbyte connector monorepo: each component carries its own version in its folder, and a merge to
`main` publishes only the components whose version changed. No git tags, no GitHub Releases. The Dev Portal shows
what is live. Decision record: [ADR-0002](adr/0002-release-model.md).

## component.yml

Every folder has one (`components/<folder>/component.yml`):

| Field | Meaning |
|---|---|
| `version` | Last released semver. It started as the highest semver from the live Dev Portal tags and the old repo's git tags (`0.0.0` if none), so the next release can never reuse an image tag that already exists in ECR. |
| `release` | `image` (build and publish the image), `template` (Generic Extractor template: sync config only, the image tag stays `latest`), `external` (released by its owners outside this repo, e.g. `tr-dbt-transformation`). |
| `apps[]` | `id`, `vendor`, `publish`. `publish: false` marks an app that runs another app's image (e.g. `keboola.flow` and `keboola.orchestrator` on the end-of-life image); a release never changes its tag, `liveTag` records it. |
| `commands` | Optional `verify`, `format`, `build` overrides for `tools/component` when detection picks the wrong command. |

These files were generated during the migration; from now on they change only through PRs.

## Changes and releases

- **Code change:** a PR that changes a component adds a line under `## Unreleased` in its `CHANGELOG.md`. Agents
  merge these PRs themselves after the gate and review.
- **Release:** a PR that raises `version` in `component.yml` and moves the `## Unreleased` lines under the new
  version. `CODEOWNERS` makes every `component.yml` change need an approval from `@keboola/component-factory` or
  `@keboola/team-components`. GitHub never lets authors approve their own PR, so an agent cannot release alone.
- **Test images:** every push builds the changed folders and pushes `<branch>-<short sha>` (never semver) to each
  app's ECR repo. To test in the platform, set `runtime.tag` on a test configuration to `tools/component test-tag`.
- **Publish (on merge to `main`):** for each folder whose `version` changed and each app with `publish: true`:
  build, push the image with that semver tag, set it in the Dev Portal, sync `component_config/`.

## Credentials

One GitHub environment per vendor, `release-keboola` and `release-kds-team`, each limited to `main`, with the same
names inside: variable `KBC_DEVELOPERPORTAL_USERNAME`, secret `KBC_DEVELOPERPORTAL_PASSWORD`. Publish jobs run once
per app and pick `environment: release-<vendor>`, so a folder serving both vendors (`ex-netsuite`, `ex-reddit-ads`,
`processor-unzip`, `wr-db-pgsql`) uses the right credentials per app. A job on any other branch gets no password.

## Guardrails

| Risk | Enforced by |
|---|---|
| Direct push to `main`, force push, branch deletion | Org ruleset `keboola` (PR required) |
| Two PRs land conflicting changes or the same version | Merge queue: checks run again on the merged result |
| An agent releases without a human | `CODEOWNERS` on `components/*/component.yml` + code-owner review rule |
| Code changed without a CHANGELOG line | Required check `ci-ok` (planned) |
| Version not semver, or not higher than the live Dev Portal tag of every app | `ci-ok` compares against the live Dev Portal (planned) |
| A version is published twice | Publish job re-checks ECR and the live tag right before it pushes; one publish per component at a time (planned). ECR tags are mutable, so this check is the only block |
| Release from a branch through CI | Credentials exist only in environments limited to `main` |
| Manual Dev Portal tag change | Vendor credentials stay on developer machines on purpose. `kbagent dev-portal` writes need a human TTY confirmation; a scheduled drift check reports live tags that differ from `main` (planned) |
| Old repo deploys over the monorepo | The old repo is archived when its component's CI moves here |
| A test tag becomes the default | Only the `main` publish job creates semver tags |

A bad release is fixed forward with a new version, or with the rollback workflow (runs only from `main`, planned).
A version number is never reused.
