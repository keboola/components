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
| `apps[]` | `id`, `vendor`, `publish`. `publish: false` marks an app whose tag a release never changes (e.g. `keboola.flow` and `keboola.orchestrator` on the end-of-life image), or an app held back because its folder is ahead of the live tag with code that never ran in production (a comment says `held`; review the diff to `liveTag`, then set `publish: true`). `liveTag` records the live tag. A held app gets no test images either. `imageFrom: <app-id>` marks an app that runs the image of another app of the same folder and moves with it: see [apps that share an image](#apps-that-share-an-image). Optional `dockerfile` and `config` (paths in the folder). `dockerfile` defaults to `Dockerfile`. `config` defaults to `component_config` only when the folder has one app; in a folder with several apps, an app without `config` gets no properties synced, so one app's schema never lands on another. Optional `version` and `notReleasedWith`: see [several apps, own versions](#several-apps-own-versions). |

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
- The apps of a folder share its code, so they are released together: a PR that raises only some of them fails
  `ci-ok`. An app left behind would stay on the old code, and its next release, maybe for an unrelated fix, would
  ship the change without anyone expecting it. The check does not look at which files changed: the whole folder
  counts as shared.
  - Apps with `publish: false` or `imageFrom` are not checked.
  - To release one app without the other on purpose, add `notReleasedWith: "<released app id> <its new version>"`
    to the app left behind, in the same PR; `ci-ok` then shows a warning instead. A line that was already on the
    base branch does not count. The line names one release, so the next release needs a new decision. Only a
    human decides this: an agent asks first, and the PR description says who decided and why.
  - The line then stays as the mark of an app that was left out. A PR that removes it without releasing that app
    fails `ci-ok`. A release of that app fails too while the line is there: it also ships every change of the
    folder made since the app's last release, not tested with it. Only a human decides this as well: after the
    human says yes, remove the line in that release PR and say in its description who decided and what was
    tested; `ci-ok` then shows a warning. Decision: [ADR-0009](adr/0009-apps-of-a-folder-release-together.md).
- Lowering a version (to match the live tag) is not a release: publish skips it, `ci-ok` shows a warning.
| `commands` | Optional `verify`, `format`, `build` overrides for `tools/component` when detection picks the wrong command. |
| `monorepo_migration` | Optional. Adoption flags `files`, `old_prs`, `tests`, each `open` or `decided`: what a person decided about how the folder survived its move from the old repo ([how to fill them](migration.md#adoption-flags)). A missing or `open` flag never blocks anything, a release neither. Never delete a flag. |

These files were generated during the migration; from now on they change only through PRs.

## Changes and releases

- **Code change:** a PR that changes a component adds a line under `## Unreleased` in its `CHANGELOG.md`. Agents
  merge these PRs themselves after the gate and review. It keeps `version` as it is, so the merge releases nothing:
  this is also the path for build, pipeline and test changes that must not reach production yet.
- **Release:** a PR that raises `version` in `component.yml` and moves the `## Unreleased` lines under the new
  version. It needs the same one approval as every PR; no code-owner rule applies (removed by decision, 2026-10-12).
  Agents open a release PR only when a human asks for it. It is checked like a code change
  ([ADR-0010](adr/0010-production-effect-change-states-release-owns.md)): `ci-ok` runs the folder's lint and tests,
  so a folder whose tests fail cannot be released, and the branch gets a test image. `ci-ok` also fails a release
  whose `CHANGELOG.md` has no new section `## <version>` with at least one line.
  Its description carries the [release summary](#release-summary).
- **Before a release, tidy the folder's test credentials:** if the folder has a `ci-<folder>` environment and its
  `component.yml` has no `ci.secret_sources` yet, or its tests need credentials kept only outside GitHub (a test
  configuration in a Keboola test project), move them to 1Password first, in a PR of its own
  (`agents/playbooks/move-ci-secrets.md`). Folders move at their release, never in bulk
  ([why](adr/0006-ci-secrets-sources-in-1password.md)). An autonomous author (no 1Password) does not move them:
  the release PR says the move waits, and a human does it later. The release rules warn when the move has not started (never fail: an urgent
  release must not wait; whether it is complete: `tools/component secret-sources check <folder>`); they learn the repository's environments from `CI_ENVIRONMENTS`, which the root CI passes.
- **Test images (`test-image` workflow):** every push to a branch other than `main` builds the folders whose code
  changed or that the branch releases, and pushes `<last branch segment>-<run number>` (never semver, never `latest`) to each app's ECR repo,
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
| `drift --vendor <vendor>` | Published image apps of one vendor whose live tag differs from `version` on `main` (markdown table); exit 1 on a difference or an app it cannot read, exit 2 when the check cannot run |
| `description-check` | A component PR has the [`After release`](#after-release) section in its description, and a release PR answers its [release summary](#release-summary) |
| `summary` | Prints the [release summary](#release-summary) for the description of a release PR |

Without `KBC_DEVELOPERPORTAL_USERNAME` and `KBC_DEVELOPERPORTAL_PASSWORD` it reads only public apps.
It works on the `components/` of the repo you run it from, also when that repo holds this kit as a git submodule;
it calls the `tools/component` next to it, not one at that repo's root.

**Drift.** A live tag can move away from `main`: a tag changed by hand in the portal, or a publish that failed. Fix
each row of `drift`:

- **Live tag lower than `main`:** publish the version on `main`, or lower `version` to the live tag when the portal
  is right (a lowered version never publishes).
- **Live tag higher than `main`** (a tag raised by hand): `version` cannot follow it, because a raised `version` must
  be higher than the live tag (`ci-ok`). Release a version above the live tag, or set the tag back in the portal
  when it was raised by mistake.

Templates, `publish: false` apps and `waveTags` are not compared. An app the reader cannot see (HTTP 403 or 404, for
example a non-public app without credentials) is listed as not read (exit 1). Exit 2 means nothing reliable was
compared: the login failed, the credentials are for another vendor than `--vendor`, the portal did not answer or
answered with another error, or no app of that vendor is in `components/`.

## After release

A code change PR releases nothing, so what the change does in production once it *is* released has to be said where
the change is made; the release PR later only raises a version
([ADR-0010](adr/0010-production-effect-change-states-release-owns.md), with an example). Every PR that must add a
CHANGELOG line, or changes what `component.yml` builds or publishes, has a section `## After release` in its
description: what changes for existing configurations, what can go wrong and how somebody would notice, what was
verified and what was not, whether a rollback works. "This PR releases nothing" is never the reason for "nothing
changes"; a change with no effect gives its real reason. A release PR has the [release summary](#release-summary)
instead.

`scripts/ship-pr.sh` stops without it (`tools/release description-check`: a heading `After release` with at least
three words under it; `SHIP_AFTER_RELEASE_LEVEL` in `scripts/ship.config.sh`). In CI the check `after-release`
runs the same on every PR, again after each edit of the description, and `ci-ok` reads the description once more in
the merge queue. Both only warn until the repository variable `AFTER_RELEASE_LEVEL` is `error`. Whether the statement
is true is the reviewer's job ([REVIEW.md](../REVIEW.md)).

## Release summary

A release ships everything merged into the folder since the app's last release, and a rebuild of the image on top.
The release PR owns that whole difference ([ADR-0010](adr/0010-production-effect-change-states-release-owns.md),
rule 3). On the release branch, `tools/release summary` prints a section `## Release summary` for the description:
per released app one item for each merged PR (with its `After release` statement) and the items `Rebuild`,
`Portal properties`, `Tests`, `Platform run`, `Way back`, each with what the tool knows as quoted lines. Write an
answer after each item: verified and how, or not verified and why; put the not verified ones first. "Not run,
because ..." is an answer; an empty item is not. A release PR that also changes code has both sections.

`description-check` compares the items with the description (same places and the same level as
[After release](#after-release)); in the merge queue a PR that landed in the folder meanwhile is a new item.
The items are read from git: when the live tag differs from `main` (a failed publish, a tag set by hand), `summary`
says so and the list can be too short. Templates and new folders have no summary. A release PR into another PR's
branch (not on the history of `main`) is not checked: a merge there releases nothing, and the check runs again once the
PR targets `main`. The merge queue always checks it.

## Root CI and publish job

- **`ci`** (every PR and the merge queue): runs `tools/component verify` for each changed folder, except folders whose
  change is metadata only and folders with their own workflow in `.github/workflows/<folder>.yml`. A changed `ci:`
  block in `component.yml` and a raised `version` count as a code change. A folder with a `ci-<folder>` environment gets its variables and
  the secrets its `ci:` block names as environment variables; public test settings come from `ci:` ([testing](testing.md)). `ci-ok` also enforces the
  release rules (`tools/release ci-check`): a CHANGELOG line, a CHANGELOG section for a released version, a version
  higher than live, an audit score that does not drop, no release of only some apps of a folder
  ([several apps, own versions](#several-apps-own-versions)), no Developer Portal link to an archived old repo or a
  missing path ([links](developer-portal.md#links)); it warns when a PR changes more than one component.
- **`publish`** (push to `main`, only with `PUBLISH_ENABLED=true`): per app, checks the live tag and ECR, builds,
  pushes, sets the tag, checks it is live, syncs `component_config/`. Started by hand from `main` with a folder, it is
  a dry run: it logs in, checks the version and ECR, builds and lists the properties, but pushes and writes nothing.
- **`drift`** (Monday 06:17 UTC, or by hand: Actions > drift > Run workflow): `tools/release drift` for both vendors,
  with the vendors' Developer Portal logins, after waiting for running publish runs. It only reads and is not a
  required check. The report is in the run summary. A red run (a live tag differs from `version` on `main`, an app
  cannot be read, or the check could not run) makes Component Factory Bot file or rewrite the CFTL ticket
  `Developer Portal drift: keboola/components`; a green run tells nobody. Close the ticket by hand when the rows are
  fixed: the bot never closes it, and a later red run files a new one. The bot needs the repository secret
  `TICKET_FACTORY_URL` (its address; a secret only so that the public run logs do not show it); without it the run
  is still red, with no ticket.

### Where the workflows live

`.github/workflows/ci.yml`, `test-image.yml`, `publish.yml`, `after-release.yml`, `drift.yml` and `devin-rerun.yml`
only say when they run. Their steps are the reusable workflows `monorepo-ci.yml`, `monorepo-test-image.yml`,
`monorepo-publish.yml`, `monorepo-after-release.yml`, `monorepo-drift.yml` and `monorepo-devin-rerun.yml` in
[keboola/component-ci](https://github.com/keboola/component-ci) (next to the old repos' `component-pipeline.yml`,
which is a separate thing); the steps they share are composite actions in its `actions/monorepo/`. The private
monorepo calls the same files with `kit-path: public`, so a CI change is one PR there and reaches both repos on merge
(callers use `@master`, decided 2026-11-12, no tag or SHA pin, as `public/` follows this repo's `main`).

`ci.yml` sets `devin-review: true`, so `ci` has the job `devin`: it fails until Devin Review has reviewed the last
commit of the pull request, and `ci-ok` is red with it. The job reads Devin's state once and does not wait. On a
small pull request it is often red at first: Devin is not done yet, or its `success` is less than 2 minutes old.
`devin-rerun.yml` then runs the failed jobs of that `ci` run again 2 minutes after Devin's `success`, and `ci-ok`
turns green without anyone's click. When it stays red, the job's line says why (`scripts/devin-status.sh` wrote
it): at Devin's spend limit or a skipped review a human puts Devin right; there is no label or other way round.
A pull request from a fork is not run again by the workflow: someone runs its failed jobs again by hand. Open
findings are not this job's matter: the ruleset of `main` requires resolved conversations.

- `ci-ok` stays a job in the caller (`needs: ci`); a job of a called workflow reports as `ci / <job>`, so the
  required check of the merge-queue ruleset keeps its name.
- **One required check**: see [below](#one-required-check) before you make anything else required.
- Test a change: point a branch's callers at your component-ci branch (`@<branch>`; the component-ci README says
  how to point its actions there too), open it as a draft PR here, show `ci-ok` green and the test image built, then
  close it. A publish dry run needs `main` (the release environments).
- **Order, when a CI change needs a tool change:** first the PR here (the tool, still working with the workflows on
  `master`), merged; then the PR in component-ci. Removing a tool is the other way round.
- **A `ci` run that does not start, with an error about permissions:** it is a full re-run of a run made before
  `ci.yml` got a permission the shared workflow now asks for. Update the PR's branch; the new run starts.

### One required check

The ruleset of `main` requires one status check, `ci-ok`, here and in the private monorepo. Keep it that way:

- **A new control that must pass before a merge becomes a job that `ci-ok` needs**, not a second required check
  and not a second required workflow. A job added to `monorepo-ci.yml` in component-ci needs nothing more: `ci-ok`
  already needs `ci`, the whole called workflow. A job that belongs to this repo only goes into `ci.yml` here and
  into `needs:` of `ci-ok`, with its result checked in the `ci-ok` step.
- A control that must not block a merge stays its own workflow and is not required (`after-release` is one: its
  rule is read again by `ci-ok` in the merge queue).
- **Why:** GitHub lists only the checks that reported. With one required check, "none reported" means CI did not
  start, and `scripts/ready-pr.sh` and `scripts/merge-pr.sh` stop on it (`ship_ci_not_started` in
  `scripts/ship.config.sh`). With two, one of them could be missing while the other reports, and nothing would see
  it. One check also keeps one name in the ruleset and one place that says what a merge needs.
- **The mechanism:** both scripts stop on every PR when the ruleset of the base branch requires more than one
  status check, and name the checks. A human then changes the ruleset back.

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
| A release ships a folder whose tests fail, or with no record of what it ships | `ci-ok` verifies a release PR like a code change and asks for the `## <version>` section. **Open:** folders with their own workflow (it runs on a release PR, outside `ci-ok`); a failed test image or platform run does not block |
| Only some apps of a folder released | Check `ci-ok` (`tools/release ci-check`); `notReleasedWith` in `component.yml` allows one release on purpose, visible in the PR |
| A change reaches production and nobody said what it does there | `scripts/ship-pr.sh` refuses a component PR without the [`After release`](#after-release) section; for every other PR the check `after-release` and `ci-ok` in the merge queue. **Open:** CI only warns until `AFTER_RELEASE_LEVEL` is `error`; whether the statement is true (the reviewer) |
| A release ships changes nobody looked at together | `scripts/ship-pr.sh` refuses a release PR that does not answer every item of its [release summary](#release-summary); CI warns until `AFTER_RELEASE_LEVEL` is `error`. **Open:** whether an answer is true (the approver) |
| Version not semver, or not higher than the live Dev Portal tag of every app | `ci-ok` compares against the live tag of public apps; the publish job checks every app again with credentials |
| A version is published twice | Publish job re-checks ECR and the live tag right before it pushes; one publish per app at a time. ECR tags are mutable, so this check is the only block |
| A CI change reaches the release jobs | The workflows live in `keboola/component-ci`: one approval there (org ruleset), like here. Release credentials still come only from this repo's environments limited to `main` |
| Release from a branch through CI | The publish job's credentials sit in environments limited to `main`. The test-image credentials work on every branch, as in the old repos. The workflows never set a tag from a branch; only a workflow changed on purpose could |
| Manual Dev Portal tag change | Vendor credentials stay on developer machines on purpose. `kbagent dev-portal` writes need a human TTY confirmation |
| Old repo deploys over the monorepo | The old repo is archived when its component's CI moves here |
| A test tag becomes the default | Only the `main` publish job creates semver tags |

A bad release is fixed forward with a new version, or rolled back in the Developer Portal (*Versions and revert*
on the app's page; the staged rollout waves follow it). A version number is never reused.
