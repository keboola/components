# Release model

Status: `component.yml`, PR-only `main`, the merge queue and the release environments are active.
Active: the root CI (`ci` workflow, check `ci-ok`) and the weekly drift check (`release-drift`). Built but off:
the publish job (`publish`), until the repository variable `PUBLISH_ENABLED` is `true`. Planned: test images. Until a component's CI moves here, its old repo still deploys it.

Same idea as the Airbyte connector monorepo: each component carries its own version in its folder, and a merge to
`main` publishes only the components whose version changed. No git tags, no GitHub Releases. The Dev Portal shows
what is live. Decision record: [ADR-0002](adr/0002-release-model.md).

## component.yml

Every folder has one (`components/<folder>/component.yml`):

| Field | Meaning |
|---|---|
| `version` | Last released semver. It started as the highest semver from the live Dev Portal tags and the old repo's git tags (`0.0.0` if none), so the next release can never reuse an image tag that already exists in ECR. |
| `release` | `image` (build and publish the image), `template` (Generic Extractor template: sync config only, the image tag stays `latest`), `external` (released by its owners outside this repo, e.g. `tr-dbt-transformation`). |
| `apps[]` | `id`, `vendor`, `publish`. `publish: false` marks an app that runs another app's image (e.g. `keboola.flow` and `keboola.orchestrator` on the end-of-life image); a release never changes its tag, `liveTag` records it. Optional `dockerfile` and `config` (paths in the folder). `dockerfile` defaults to `Dockerfile`. `config` defaults to `component_config` only when the folder has one app; in a folder with several apps, an app without `config` gets no properties synced, so one app's schema never lands on another. |
| `commands` | Optional `verify`, `format`, `build` overrides for `tools/component` when detection picks the wrong command. |

These files were generated during the migration; from now on they change only through PRs.

## Changes and releases

- **Code change:** a PR that changes a component adds a line under `## Unreleased` in its `CHANGELOG.md`. Agents
  merge these PRs themselves after the gate and review.
- **Release:** a PR that raises `version` in `component.yml` and moves the `## Unreleased` lines under the new
  version. It needs the same one approval as every PR; no code-owner rule applies (removed by decision, 2026-10-12).
  Agents open a release PR only when a human asks for it.
- **Test images:** every push builds the changed folders and pushes `<branch>-<short sha>` (never semver) to each
  app's ECR repo. To test in the platform, set `runtime.tag` on a test configuration to `tools/component test-tag`.
- **Publish (on merge to `main`):** for each folder whose `version` changed and each app with `publish: true`:
  build, push the image with that semver tag, set it in the Dev Portal, sync `component_config/`.

## Credentials

One GitHub environment per vendor, `release-keboola` and `release-kds-team`, each limited to `main`, with the same
names inside: variable `KBC_DEVELOPERPORTAL_USERNAME`, secret `KBC_DEVELOPERPORTAL_PASSWORD`. Publish jobs run once
per app and pick `environment: release-<vendor>`, so a folder serving both vendors (`ex-netsuite`, `ex-reddit-ads`,
`processor-unzip`, `wr-db-pgsql`) uses the right credentials per app. A job on any other branch gets no password.

## Tools

`tools/release` reads the live Developer Portal and compares it with this repo. It never writes to the portal.

| Command | What it does |
|---|---|
| `drift` | Live tag of every app against `version`, and `component_config/` files that differ from the live properties (what the first publish would overwrite) |
| `version-sync [--apply]` | Raises `version` where a live tag is higher (the old repo released after the snapshot) |
| `catch-up [<folder>...] [--check] [--apply]` | Old-repo commits after the snapshot in `catalog.json`, up to the highest semver tag; `--check` tests that they apply, `--apply` imports them and moves the snapshot |
| `archive-plan [--apply]` | Old GitHub repos to archive, with open PRs and the repos a human must decide on |
| `credentials` | Portal login and ECR access for every app we publish (needs the `release-<vendor>` credentials) |
| `publish-plan`, `publish-check`, `properties`, `live-tag` | The steps the publish job runs |
| `ci-plan`, `ci-check` | The steps of the root CI: folders to verify, and the release rules of `ci-ok` |

Without `KBC_DEVELOPERPORTAL_USERNAME` and `KBC_DEVELOPERPORTAL_PASSWORD` it reads only public apps; the rest show as
`unknown`. The `release-drift` workflow runs `drift` and `credentials` with the vendor credentials on `main`.

## Root CI and publish job

- **`ci`** (every PR and the merge queue): runs `tools/component verify` for each changed folder, except folders whose
  change is metadata only and folders with their own workflow in `.github/workflows/<folder>.yml`. A folder with a
  `ci-<folder>` environment gets its variables and secrets as environment variables. `ci-ok` also enforces the
  release rules (`tools/release ci-check`): a CHANGELOG line, a version higher than live, an audit score that does
  not drop; it warns when a PR changes more than one component.
- **`publish`** (push to `main`, only with `PUBLISH_ENABLED=true`): per app, checks the live tag and ECR, builds,
  pushes, sets the tag, checks it is live, syncs `component_config/`. Started by hand from `main` with a folder, it is
  a dry run: it logs in, checks the version and ECR, builds and lists the properties, but pushes and writes nothing.

## Cutover from the old repos

Run on one day, in this order; every step has a dry run first:

1. Freeze the old repos: no merges, no tags. Handle their open PRs (`tools/release archive-plan` lists them).
2. `tools/release catch-up --check`, then `--apply`: import what the old repos changed after the snapshot.
3. `tools/release version-sync --apply`: no `version` lower than its live tag.
4. Merge both, then archive the old repos (`tools/release archive-plan --apply`), so none can deploy over this repo.
5. Set the repository variable `PUBLISH_ENABLED` to `true`: from now on a version change on `main` publishes.

## Guardrails

| Risk | Enforced by |
|---|---|
| Direct push to `main`, force push, branch deletion | Org ruleset `keboola` (PR required) |
| Two PRs land conflicting changes or the same version | Merge queue: checks run again on the merged result |
| An agent releases without a human | **Open:** only the org rule of one approval, which the PR reviewer bot can also give |
| Code changed without a CHANGELOG line | Check `ci-ok` (`tools/release ci-check`); make it required in the ruleset |
| Version not semver, or not higher than the live Dev Portal tag of every app | `ci-ok` compares against the live tag of public apps; the publish job checks every app again with credentials |
| A version is published twice | Publish job re-checks ECR and the live tag right before it pushes; one publish per app at a time. ECR tags are mutable, so this check is the only block |
| Release from a branch through CI | Credentials exist only in environments limited to `main` |
| Manual Dev Portal tag change | Vendor credentials stay on developer machines on purpose. `kbagent dev-portal` writes need a human TTY confirmation; the weekly `release-drift` workflow reports live tags and properties that differ from `main` |
| Old repo deploys over the monorepo | The old repo is archived when its component's CI moves here |
| A test tag becomes the default | Only the `main` publish job creates semver tags |

A bad release is fixed forward with a new version, or rolled back in the Developer Portal (*Versions and revert*
on the app's page; the staged rollout waves follow it). A version number is never reused.
