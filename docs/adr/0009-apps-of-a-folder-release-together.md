# ADR-0009: The apps of a folder are released together; the release check blocks a release of only some

- **Status:** Proposed
- **Date:** 2026-12-01
- **Ticket / PR:** CFTL-963 (found in CFTL-884), keboola/components#462
- **Supersedes:** none

## Context

Some folders build one image per app from the same code, and each app has its own `version` in `component.yml`
([release](../release.md#several-apps-own-versions)). Publish takes only the apps whose version rose. Until now
nothing checked what happens to the other apps: a fix of the common code released in one app stays out of the
other one, and the next release of that other app, maybe for an unrelated fix, ships the change without anyone
expecting it. CFTL-884 was the first case: a fix of code that two writers share, with a release of one of them.

Today three folders have apps with their own versions, all in the private repository that uses this kit. Folders
whose apps share one `version` are not affected: their apps always rise together.

The repo's rule is that a guardrail is a mechanism, not a line in a doc (`AGENTS.md`, section 1).

## Decision

- The whole folder counts as code shared by its apps. The check does not look at which files changed.
- `ci-ok` (`tools/release ci-check`) fails a PR that raises the version of some published image apps of a folder
  while another published image app of the same folder keeps its version: one error per app left behind.
- A new app added to a folder counts as released, so the same rule applies to it.
- Apps with `publish: false` or `imageFrom` are not counted on either side.
- The way out, on purpose: `notReleasedWith: "<released app id> <its new version>"` on the app left behind. The
  error becomes a warning. The line names one release and counts only when the same PR adds it, so every release
  needs its own decision, visible in the PR diff.
- The decision to leave an app out belongs to a human. The error says so: an agent stops and asks, and the PR
  description names who decided and why. This is an instruction in the error text; no mechanism enforces it.
- The line stays as the mark of an app that was left out. Its next release is an error while the line is there:
  it also ships every change of the folder made since its last release, and nobody tested them with it. Removing
  the line in that release PR is how a human agrees; the error becomes a warning. A warning alone was built first
  and rejected in review: it stops nothing, and no agent reads the annotations of `ci-ok`.
- A PR that removes the line without releasing its app is an error, so the mark cannot disappear before that
  release. A second release without the app rewrites the line to the new version; the mark stays.

## Considered and rejected

- **Count only files that both images get** (read each app's Dockerfile: `COPY` and `ADD` sources, `ARG`
  defaults, `.dockerignore`; compare with the changes since the other app's last release): built first and tried
  on the three folders. It blocks fewer releases, but it has to guess: variables it cannot fill, bind mounts,
  renamed folders, a moved Dockerfile. A wrong guess lets a shared change through without a word. Rejected by the
  ticket's assignee after a talk with a colleague: the simple rule cannot miss a case and is easy to explain.
- **Leave tests and metadata out of "shared":** part of the option above; it needs the same file reading. Rejected
  with it.
- **A rule in the docs only:** that is the state before this change; it did not hold in CFTL-884. Rejected by the
  repo's rule on guardrails.
- **One `version` for the whole folder again:** nothing to check then, but the apps of these folders have their own
  version numbers, live for customers; one number would have to jump for some of them. Not asked for by the
  ticket. Rejected.
- **Check at publish time instead of in the PR:** the publish job runs after the merge, when the choice is already
  made. Rejected.

## Consequences

- A release of one app of such a folder always needs a decision about the other apps: raise them too, or add the
  line. This holds even when only tests or one app's own code changed.
- Adding an app to a folder with per-app versions needs the same decision for every app already there.
- The rule applies as soon as it is on `main`, also in a repository that uses the kit at `main`, and to PRs that
  are already open there.
- Known limit: both human decisions (leave an app out; release an app that was left out) are only asked for in
  the error text. The author of the PR can still add or remove the line and the PR reviewer bot can approve the PR
  ([release](../release.md#guardrails), "An agent releases without a human").
- Known limit: the check does not know whether the app was tested. The line only says that the app was left out;
  the human who agrees says what was tested.
