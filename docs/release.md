# Release model

Status: `component.yml`, PR-only `main`, the merge queue and the release environments are active.
Active: the root CI (`ci` workflow, check `ci-ok`), test images (`test-image`) on every branch push, and the publish
job (`publish`): the repository variable `PUBLISH_ENABLED` is `true` since 2026-11-12 in this repo and the private
one. The old repos are archived.

Same idea as the Airbyte connector monorepo: each component carries its own version in its folder, and a merge to
`main` publishes only the components whose version changed. No git tags, no GitHub Releases. The Dev Portal shows
what is live. Decision record: [ADR-0002](adr/0002-release-model.md).

## component.yml

Every folder has one (`components/<folder>/component.yml`):

| Field | Meaning |
|---|---|
| `version` | Last released semver. It started as the highest semver from the live Dev Portal tags and the old repo's git tags (`0.0.0` if none), so the next release can never reuse an image tag that already exists in ECR. An app's own `version` wins over it; a folder whose apps all carry one leaves it out. |
| `release` | `image` (build and publish the image), `template` (Generic Extractor template: sync config only, the image tag stays `latest`), `external` (released by its owners outside this repo, e.g. `tr-dbt-transformation`). |
| `apps[]` | `id`, `vendor`, `publish`. `publish: false` marks an app whose tag a release never changes (e.g. `keboola.flow` and `keboola.orchestrator` on the end-of-life image), or an app held back because its folder is ahead of the live tag with code that never ran in production (a comment says `held`; review the diff to `liveTag`, then set `publish: true`). `liveTag` records the live tag. A held app gets no test images either. `imageFrom: <app-id>` marks an app that runs the image of another app of the same folder and moves with it: see [apps that share an image](#apps-that-share-an-image). Optional `dockerfile` and `config` (paths in the folder). `dockerfile` defaults to `Dockerfile`. `config` defaults to `component_config` only when the folder has one app; in a folder with several apps, an app without `config` gets no properties synced, so one app's schema never lands on another. Optional `version`: see [several apps, own versions](#several-apps-own-versions). |

### Apps that share an image

Some apps have no image of their own: the Developer Portal points them at another app's image repository, with other
fixed image parameters (e.g. `keboola.ex-azure-cost-management-sp` runs `keboola.ex-azure-cost-management`). The old
repos pushed the image once and set the same tag on both apps. Mark such an app with `imageFrom`:

```yaml
apps:
  - id: <vendor>.<app>
    vendor: <vendor>
  - id: <vendor>.<app>-variant
    vendor: <vendor>
    imageFrom: <vendor>.<app>
```

- The app releases with the folder's version, which must equal the image app's version (`ci-ok` checks it).
- The publish job builds and pushes nothing for it: job `follow` waits for job `publish`, checks that the image tag
  is in ECR, sets the tag in the Developer Portal and syncs its `config` (none unless set). Test images skip it.
- `imageFrom` must name an app of the same folder with `publish: true` and its own image.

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
- Shared code goes into every image that copies it (check each app's Dockerfile). When a release ships a shared
  change, decide for each other app whether it needs the change too, and raise its version in the same PR if so.
  Nothing checks this: a shared fix released in one app only stays out of the others until their next release.
- Lowering a version (to match the live tag) is not a release: publish skips it, `ci-ok` shows a warning.
| `commands` | Optional `verify`, `format`, `build` overrides for `tools/component` when detection picks the wrong command. |

These files were generated during the migration; from now on they change only through PRs.

## Changes and releases

- **Code change:** a PR that changes a component adds a line under `## Unreleased` in its `CHANGELOG.md`. Agents
  merge these PRs themselves after the gate and review. It keeps `version` as it is, so the merge releases nothing:
  this is also the path for build, pipeline and test changes that must not reach production yet. Its description
  says what the change does once it is released ([After release](#after-release)).
- **Release:** a PR that raises `version` in `component.yml` and moves the `## Unreleased` lines under the new
  version. It needs the same one approval as every PR; no code-owner rule applies (removed by decision, 2026-10-12).
  Agents open a release PR only when a human asks for it.
- **Before a release, tidy the folder's test credentials:** if the folder has a `ci-<folder>` environment and its
  `component.yml` has no `ci.secret_sources` yet, or its tests need credentials kept only outside GitHub (a test
  configuration in a Keboola test project), move them to 1Password first, in a PR of its own
  (`agents/playbooks/move-ci-secrets.md`). Folders move at their release, never in bulk
  ([why](adr/0006-ci-secrets-sources-in-1password.md)). The release rules warn when the move has not started (never fail: an urgent
  release must not wait; whether it is complete: `tools/component secret-sources check <folder>`); they learn the repository's environments from `CI_ENVIRONMENTS`, which the root CI passes.
- **Test images (`test-image` workflow):** every push to a branch other than `main` builds the folders whose code
  changed and pushes `<last branch segment>-<run number>` (never semver, never `latest`) to each app's ECR repo,
  as component-ci did in the old repos. When the folder's `ci-<folder>` environment has `KBC_TEST_PROJECT_CONFIGS` and `KBC_STORAGE_TOKEN`, those
  configurations then run in the platform with that tag (`KBC_HOST` picks another stack). To test by hand, set
  `runtime.tag` on a test configuration to what `tools/component test-tag` prints.
- **Publish (on merge to `main`):** for each app with `publish: true` whose version rose (its own `version`, or the
  folder's): build, push the image with that semver tag, set it in the Dev Portal, sync `component_config/`.

## Build inputs (`build:` in `component.yml`)

test-image and publish build every app with `tools/release build <folder> <app>`. The workflows are the same for
every folder; what is special about a folder's build lives in its `component.yml`:

```yaml
build:                      # every app of the folder
  secrets:                  # build arg -> repository (or environment) variable or secret that holds the value
    AWS_ACCESS_KEY_ID: DRIVERS_AWS_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY: DRIVERS_AWS_SECRET_ACCESS_KEY
  args:                     # build arg -> plain value
    STACK: "prod"
apps:
  - id: keboola.ex-db-pgsql
    build:
      target: base          # an app's own build: wins over the folder's
```

- Only the names a folder declares reach its build; other secrets of the repository never do. A declared name that
  is not set fails the build with its name, before Docker runs.
- Without `target` Docker builds the Dockerfile's last stage.
- After the build the image starts once with an empty configuration. A missing library, class or command fails the build,
  so `publish` never pushes an image that cannot start. A missing configuration does not fail it, nor does a program that
  still runs after a minute. A failed publish leaves the live tag as it was; the fixed release needs a new `version`.
- False alarm, or a release that cannot wait: `build.skip_start_check: <reason>` in `component.yml`, in the same PR as the
  `version`. The log of the build shows a warning with the reason. Remove the line when the check is fixed.
- A changed `build:` (or an app's `dockerfile`) builds new test images, although `component.yml` is otherwise
  metadata.
- Driver downloads: database components that fetch drivers from `s3://keboola-drivers` while building declare
  the repository-level key (variable `DRIVERS_AWS_ACCESS_KEY_ID`, secret `DRIVERS_AWS_SECRET_ACCESS_KEY`, both
  monorepos), as above.

## Credentials

One GitHub environment per vendor, `release-keboola` and `release-kds-team`, each limited to `main`, with the same
names inside: variable `KBC_DEVELOPERPORTAL_USERNAME`, secret `KBC_DEVELOPERPORTAL_PASSWORD`. Publish jobs run once
per app and pick `environment: release-<vendor>`, so a folder serving both vendors (`ex-netsuite`, `ex-reddit-ads`,
`processor-unzip`, `wr-db-pgsql`) uses the right credentials per app.

Test images use repository-level credentials that work on every branch, as the old repos did: variable
`KBC_DEVELOPERPORTAL_USERNAME_<VENDOR>` and secret `KBC_DEVELOPERPORTAL_PASSWORD_<VENDOR>` (`KEBOOLA`, `KDS_TEAM`).
The root CI never passes them to component tests.

The values of the Developer Portal logins live in the 1Password vault `Component Factory CI`, in items tagged
`ci:repo`; each item's notes list its places in GitHub and how to renew it. They are written to GitHub by hand:
`tools/component secret-sources` handles the secrets of folders only. The driver bucket key and the kit deploy key
have no item there yet.

## Tools

`tools/release` holds the steps of the two workflows. It reads the live Developer Portal and never writes to it.

| Command | What it does |
|---|---|
| `publish-plan`, `publish-check`, `properties`, `live-tag` | The steps the publish job runs (`publish-plan --follow`: the `imageFrom` apps, whose tag only moves) |
| `ci-plan`, `ci-check` | The steps of the root CI: folders to verify, and the release rules of `ci-ok` |
| `description-check` | The `After release` section of a PR description, handed over as a file ([After release](#after-release)) |

Without `KBC_DEVELOPERPORTAL_USERNAME` and `KBC_DEVELOPERPORTAL_PASSWORD` it reads only public apps.
It works on the `components/` of the repo you run it from, also when that repo holds this kit as a git submodule;
it calls the `tools/component` next to it, not one at that repo's root.

## After release

Decision: [ADR-0010](adr/0010-production-effect-change-states-release-owns.md). *When* a change reaches production (a code change PR
releases nothing) and *what* it does once it is there are two facts. The PR that makes the change states the
second one, because the release PR later only raises a version.

Every PR that must add a CHANGELOG line, and every `component.yml` change of what is built or published (`build`,
`dockerfile`, `publish`, `config`, `imageFrom`), has this section in its description:

```markdown
## After release

The image is rebuilt. Libraries have the versions of the live image 0.1.3; OS packages come from the archive and
can differ, which would show as a failed start of the job. Expected: no change for existing configurations.
Not verified: no run in the platform. Rollback to 0.1.3 works: the component keeps no state.
```

It answers in plain words: what changes for existing configurations once this is released (configuration, output
tables, state, sync actions, the form); what can go wrong and how somebody would notice; what was verified and what
was not; whether a rollback to the previous tag still works. There is no rule for "this change does not ship":
a change with no effect says so with its reason ("test files only; the image carries them, a job never runs them").
The `CHANGELOG.md` stays the public list of changes; nothing of this goes into it.
A release PR (a raised `version` and the `## Unreleased` lines moved under it) does not need this section: what a
release owes is rule 3 of the ADR, the summary of everything it ships, which no tool checks yet.

What the check (`tools/release description-check`, the rules in `tools/pr_description.py`) accepts:

```text
a Markdown heading whose whole text is "After release"
    any heading level and letter case; emoji and punctuation around the words are ignored
    not counted: inside a code block, an HTML comment, a collapsed <details> block, a quote or a list
the text under it, up to the next heading of the same level, a horizontal line, or the end
    not counted: HTML comments, links, struck-through, quoted or collapsed text
passes with at least 3 words and no TODO / TBD / FIXME
```

A bold line instead of a heading, "After the release", or the statement on the heading line are stopped; the
message names the line. The check cannot tell a true statement from an empty sentence: the reviewer reads the
section against the diff. How the check was proven on descriptions its author had never seen:
[blind baseline](../tools/tests/pr_descriptions/README.md).

Where it runs: `scripts/ship-pr.sh`, before it opens a PR and on the description of a PR that is already open
(`SHIP_AFTER_RELEASE_LEVEL` in `scripts/ship.config.sh`: `error` stops, `warn` only shows).

## Root CI and publish job

- **`ci`** (every PR and the merge queue): runs `tools/component verify` for each changed folder, except folders whose
  change is metadata only and folders with their own workflow in `.github/workflows/<folder>.yml`. A changed `ci:`
  block in `component.yml` counts as a code change. A folder with a `ci-<folder>` environment gets its variables and
  the secrets its `ci:` block names as environment variables; public test settings come from `ci:` ([testing](testing.md)). `ci-ok` also enforces the
  release rules (`tools/release ci-check`): a CHANGELOG line, a version higher than live, an audit score that does
  not drop; it warns when a PR changes more than one component.
- **`publish`** (push to `main`, only with `PUBLISH_ENABLED=true`): per app, checks the live tag and ECR, builds,
  pushes, sets the tag, checks it is live, syncs `component_config/`. Started by hand from `main` with a folder, it is
  a dry run: it logs in, checks the version and ECR, builds and lists the properties, but pushes and writes nothing.

### Where the workflows live

`.github/workflows/ci.yml`, `test-image.yml` and `publish.yml` only say when they run. Their steps are the reusable
workflows `monorepo-ci.yml`, `monorepo-test-image.yml` and `monorepo-publish.yml` in
[keboola/component-ci](https://github.com/keboola/component-ci) (next to the old repos' `component-pipeline.yml`,
which is a separate thing); the steps they share are composite actions in its `actions/monorepo/`. The private
monorepo calls the same files with `kit-path: public`, so a CI change is one PR there and reaches both repos on merge
(callers use `@master`, decided 2026-11-12, no tag or SHA pin, as `public/` follows this repo's `main`).

- `ci-ok` stays a job in the caller (`needs: ci`); a job of a called workflow reports as `ci / <job>`, so the
  required check of the merge-queue ruleset keeps its name.
- Test a change: point a branch's callers at your component-ci branch (`@<branch>`; the component-ci README says
  how to point its actions there too), open it as a draft PR here, show `ci-ok` green and the test image built, then
  close it. A publish dry run needs `main` (the release environments).
- **Order, when a CI change needs a tool change:** first the PR here (the tool, still working with the workflows on
  `master`), merged; then the PR in component-ci. Removing a tool is the other way round.

## Cutover from the old repos

Done on 2026-11-12: `PUBLISH_ENABLED` is `true` and the old repos are archived. Before that, every folder was caught
up to what its old repo last released (code, and a `version` not lower than the live tag). A publish dry run of one
folder still checks the credentials and the build from `main` at any time.

## Guardrails

| Risk | Enforced by |
|---|---|
| Direct push to `main`, force push, branch deletion | Org ruleset `keboola` (PR required) |
| Two PRs land conflicting changes or the same version | Merge queue: checks run again on the merged result |
| An agent releases without a human | **Open:** only the org rule of one approval, which the PR reviewer bot can also give |
| Code changed without a CHANGELOG line | Check `ci-ok` (`tools/release ci-check`); make it required in the ruleset |
| A change reaches production and nobody said what it does there | `scripts/ship-pr.sh` refuses a component PR without the `After release` section (`tools/release description-check`). **Open:** PRs not opened by the script (the check in CI is the next step of [ADR-0010](adr/0010-production-effect-change-states-release-owns.md)); whether the statement is true (the reviewer, [REVIEW.md](../REVIEW.md)) |
| Version not semver, or not higher than the live Dev Portal tag of every app | `ci-ok` compares against the live tag of public apps; the publish job checks every app again with credentials |
| A version is published twice | Publish job re-checks ECR and the live tag right before it pushes; one publish per app at a time. ECR tags are mutable, so this check is the only block |
| A CI change reaches the release jobs | The workflows live in `keboola/component-ci`: one approval there (org ruleset), like here. Release credentials still come only from this repo's environments limited to `main` |
| Release from a branch through CI | The publish job's credentials sit in environments limited to `main`. The test-image credentials work on every branch, as in the old repos. The workflows never set a tag from a branch; only a workflow changed on purpose could |
| Manual Dev Portal tag change | Vendor credentials stay on developer machines on purpose. `kbagent dev-portal` writes need a human TTY confirmation |
| Old repo deploys over the monorepo | The old repo is archived when its component's CI moves here |
| A test tag becomes the default | Only the `main` publish job creates semver tags |

A bad release is fixed forward with a new version, or rolled back in the Developer Portal (*Versions and revert*
on the app's page; the staged rollout waves follow it). A version number is never reused.
