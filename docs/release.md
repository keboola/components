# Release model

Status: `component.yml`, PR-only `main`, the merge queue and the release environments are active.
Active: the root CI (`ci` workflow, check `ci-ok`). Built but off:
the publish job (`publish`), until the repository variable `PUBLISH_ENABLED` is `true`. Test images (`test-image`) run
on every branch push. Until a component's CI moves here, its old repo still deploys it.

Same idea as the Airbyte connector monorepo: each component carries its own version in its folder, and a merge to
`main` publishes only the components whose version changed. No git tags, no GitHub Releases. The Dev Portal shows
what is live. Decision record: [ADR-0002](adr/0002-release-model.md).

## component.yml

Every folder has one (`components/<folder>/component.yml`):

| Field | Meaning |
|---|---|
| `version` | Last released semver. It started as the highest semver from the live Dev Portal tags and the old repo's git tags (`0.0.0` if none), so the next release can never reuse an image tag that already exists in ECR. An app's own `version` wins over it; a folder whose apps all carry one leaves it out. |
| `release` | `image` (build and publish the image), `template` (Generic Extractor template: sync config only, the image tag stays `latest`), `external` (released by its owners outside this repo, e.g. `tr-dbt-transformation`). |
| `apps[]` | `id`, `vendor`, `publish`. `publish: false` marks an app that runs another app's image (e.g. `keboola.flow` and `keboola.orchestrator` on the end-of-life image); a release never changes its tag, `liveTag` records it. Optional `dockerfile` and `config` (paths in the folder). `dockerfile` defaults to `Dockerfile`. `config` defaults to `component_config` only when the folder has one app; in a folder with several apps, an app without `config` gets no properties synced, so one app's schema never lands on another. Optional `version`: see [several apps, own versions](#several-apps-own-versions). |

### Several apps, own versions

Some folders build one image per app from shared code (each app's `dockerfile` in its own subfolder, the shared
code next to them), and each app keeps its own version line. Give each such app its own `version`:

```yaml
apps:
  - id: <vendor>.<app-a>
    vendor: <vendor>
    dockerfile: apps/app_a/Dockerfile
    version: "1.2.0"
  - id: <vendor>.<app-b>
    vendor: <vendor>
    dockerfile: apps/app_b/Dockerfile
    version: "0.9.3"
```

- A release raises the version of each app it ships; publish takes only apps whose version rose.
- A change in an app's own subfolder (where its Dockerfile is) reaches only that app. Any other change in the
  folder (shared code) reaches every app. `ci-ok` fails a release PR that leaves out an app reached by a change
  since the folder's last release, so a shared fix never ships in one app and stays out of the other.
- Lowering a version (to match the live tag) is not a release: publish skips it, `ci-ok` shows a warning.
| `commands` | Optional `verify`, `format`, `build` overrides for `tools/component` when detection picks the wrong command. |

These files were generated during the migration; from now on they change only through PRs.

## Changes and releases

- **Code change:** a PR that changes a component adds a line under `## Unreleased` in its `CHANGELOG.md`. Agents
  merge these PRs themselves after the gate and review.
- **Release:** a PR that raises `version` in `component.yml` and moves the `## Unreleased` lines under the new
  version. It needs the same one approval as every PR; no code-owner rule applies (removed by decision, 2026-10-12).
  Agents open a release PR only when a human asks for it.
- **Test images (`test-image` workflow):** every push to a branch other than `main` builds the folders whose code
  changed and pushes `<last branch segment>-<run number>` (never semver, never `latest`) to each app's ECR repo,
  as component-ci did in the old repos. When the folder's `ci-<folder>` environment has `KBC_TEST_PROJECT_CONFIGS` and `KBC_STORAGE_TOKEN`, those
  configurations then run in the platform with that tag (`KBC_HOST` picks another stack). To test by hand, set
  `runtime.tag` on a test configuration to what `tools/component test-tag` prints.
- **Publish (on merge to `main`):** for each app with `publish: true` whose version rose (its own `version`, or the
  folder's): build, push the image with that semver tag, set it in the Dev Portal, sync `component_config/`.

## Credentials

One GitHub environment per vendor, `release-keboola` and `release-kds-team`, each limited to `main`, with the same
names inside: variable `KBC_DEVELOPERPORTAL_USERNAME`, secret `KBC_DEVELOPERPORTAL_PASSWORD`. Publish jobs run once
per app and pick `environment: release-<vendor>`, so a folder serving both vendors (`ex-netsuite`, `ex-reddit-ads`,
`processor-unzip`, `wr-db-pgsql`) uses the right credentials per app.

Test images use repository-level credentials that work on every branch, as the old repos did: variable
`KBC_DEVELOPERPORTAL_USERNAME_<VENDOR>` and secret `KBC_DEVELOPERPORTAL_PASSWORD_<VENDOR>` (`KEBOOLA`, `KDS_TEAM`).
The root CI never passes them to component tests.

## Tools

`tools/release` holds the steps of the two workflows. It reads the live Developer Portal and never writes to it.

| Command | What it does |
|---|---|
| `publish-plan`, `publish-check`, `properties`, `live-tag` | The steps the publish job runs |
| `ci-plan`, `ci-check` | The steps of the root CI: folders to verify, and the release rules of `ci-ok` |

Without `KBC_DEVELOPERPORTAL_USERNAME` and `KBC_DEVELOPERPORTAL_PASSWORD` it reads only public apps.

## Root CI and publish job

- **`ci`** (every PR and the merge queue): runs `tools/component verify` for each changed folder, except folders whose
  change is metadata only and folders with their own workflow in `.github/workflows/<folder>.yml`. A folder with a
  `ci-<folder>` environment gets its variables and secrets as environment variables. `ci-ok` also enforces the
  release rules (`tools/release ci-check`): a CHANGELOG line, a version higher than live, every app a shared
  change reaches released together, an audit score that does not drop; it warns when a PR changes more than one
  component.
- **`publish`** (push to `main`, only with `PUBLISH_ENABLED=true`): per app, checks the live tag and ECR, builds,
  pushes, sets the tag, checks it is live, syncs `component_config/`. Started by hand from `main` with a folder, it is
  a dry run: it logs in, checks the version and ECR, builds and lists the properties, but pushes and writes nothing.

## Cutover from the old repos

Before `PUBLISH_ENABLED` is set to `true`, the old repos must stop deploying, and every folder must hold what its old
repo last released (code, and a `version` not lower than the live tag). How to get there is decided when the cutover
date is set; a publish dry run of one folder checks the credentials and the build from `main` at any time.

## Guardrails

| Risk | Enforced by |
|---|---|
| Direct push to `main`, force push, branch deletion | Org ruleset `keboola` (PR required) |
| Two PRs land conflicting changes or the same version | Merge queue: checks run again on the merged result |
| An agent releases without a human | **Open:** only the org rule of one approval, which the PR reviewer bot can also give |
| Code changed without a CHANGELOG line | Check `ci-ok` (`tools/release ci-check`); make it required in the ruleset |
| Version not semver, or not higher than the live Dev Portal tag of every app | `ci-ok` compares against the live tag of public apps; the publish job checks every app again with credentials |
| A shared fix ships in one app of a multi-app folder but not the other | `ci-ok` fails the release PR until every app the changes since the last release reach has a higher version |
| A version is published twice | Publish job re-checks ECR and the live tag right before it pushes; one publish per app at a time. ECR tags are mutable, so this check is the only block |
| Release from a branch through CI | The publish job's credentials sit in environments limited to `main`. The test-image credentials work on every branch, as in the old repos. The workflows never set a tag from a branch; only a workflow changed on purpose could |
| Manual Dev Portal tag change | Vendor credentials stay on developer machines on purpose. `kbagent dev-portal` writes need a human TTY confirmation |
| Old repo deploys over the monorepo | The old repo is archived when its component's CI moves here |
| A test tag becomes the default | Only the `main` publish job creates semver tags |

A bad release is fixed forward with a new version, or rolled back in the Developer Portal (*Versions and revert*
on the app's page; the staged rollout waves follow it). A version number is never reused.
