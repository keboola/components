# ADR-0010: The apps of a folder share one version and are released together

- **Status:** Proposed
- **Date:** 2026-12-01
- **Ticket / PR:** #466
- **Supersedes:** none. It is an alternative to ADR-0009 ("the apps of a folder are released together; the release
  check blocks a release of only some"), proposed in #462 and not merged. Only one of the two can be accepted.

## Context

A folder can serve several Developer Portal apps. Their images are built from the same folder, so a change of its
code can reach more than one app. `component.yml` supports two version models today
([release](../release.md)): one `version` for the folder (a release ships every published app), or an own `version`
per app ("Several apps, own versions": a release ships only the apps whose version rose).

**What exists (public repo, `main` on 2026-12-01).** 20 folders serve more than one app. All 20 use one folder
version. What their images share:

| Kind | Folders | Shared code |
|---|---|---|
| One Dockerfile, several apps | 11 (e.g. `ex-meta`, `wr-db-snowflake`, `ex-generic`) | everything: same image |
| `imageFrom` | 3 (`ex-azure-cost-management`, `wr-firebolt`, `wr-storage`) | everything: same image |
| One Dockerfile per app | `ex-wr-acumatica`, `ex-wr-odoo` (`packages/`), `ex-wr-kafka` (`common/`), `ex-wr-iceberg` (dependencies and lock file), `wr-embeddings-v2` (all code is in `_common/`) | part of the code |
| One Dockerfile per app, nothing shared | `ex-wr-motherduck` (each image copies only its own subfolder) | none |

The private monorepo that uses the same kit has 9 multi-app folders: 6 with one folder version (1 of them with
`imageFrom`) and 3 with an own version per app. In those 3, both images copy shared code.

Live tags of apps in one folder differ today only in `ex-wr-kafka` (extractor 0.0.7, writer 0.0.5, the writer
held with `publish: false`), `wr-embeddings-v2` (0.0.15, 0.0.7, 0.0.13, all three held) and the 3 private folders.

**Where "own versions" comes from.**

- Record: ADR-0002 (Proposed) describes one `version` per folder. The own version per app came with the release
  tooling in #153 (2026-11-10): "Whether a shared change also needs a release of the other apps is the author's
  decision (documented, not checked)." The same day the private monorepo used it for a folder whose old repository
  had versioned each image from its own `VERSION` file: the folder's single version came from the old git tag, and
  its first release would have sent the same wrong number to both apps. Two more private folders got own versions
  when a new app (first live version 0.1.0) was added to a folder whose first app had a much higher version.
- Record: in the old repositories, `component-kafka`, `component-iceberg`, `component-motherduck` and
  `component-embeddings-v2` took each image tag from a per-app `VERSION` file and deployed an app only when that
  file changed. `component-acumatica` and `component-odoo` released both apps on every git tag. Old repositories
  with one Dockerfile and several apps pushed one tag to all of them.
- Inference: own versions were chosen to carry each app's version line over from the old repositories without a
  wrong first release. No discussion of how shared code should then be released is recorded; #153 left it to the
  author of each release PR.
- Record (asked in the team while this ADR was proposed): own versions were also a way to limit risk. When a new
  app was added next to a widely used app of the same folder, the new app needed a large change (connection
  security among others). Releasing only the new app kept that change away from the existing app's users, whose
  working setups it might break. Releasing together is the ideal; own versions were the relief when a release of
  every app felt too risky.
- Record: the same per-app `VERSION` files made the migration hold apps that were not ahead of production. Most
  likely case: the `ex-wr-kafka` writer runs live 0.0.5, built from git tag 0.0.6, whose writer code equals the
  folder except two log lines.

**The problem.** With own versions, a shared change released in one app waits in the other app and ships with its
next release, maybe an urgent fix of something unrelated. At that point nobody reviews the waiting change: the
release PR shows only the new CHANGELOG lines. The repo's rule is that a guardrail is a mechanism, not a doc line
(`AGENTS.md`, section 1); "Nothing checks this" in `docs/release.md` is such a doc line.

**How the scenarios below were produced.** On a scratch copy of `main` (and of #462 for its check), each scenario
is one commit; `tools/release publish-plan --before <base> --after HEAD` says what the merge publishes and
`tools/release ci-check` what `ci-ok` says.

## Options

**A. One version per folder; every published app is released at it.**
Mechanism: the data model. There is one number, so the apps cannot drift apart; nothing needs a check.
Scenario: a fix in `ex-wr-odoo/packages/`, version 0.1.8 -> 0.1.9: publish-plan = `keboola.ex-odoo` 0.1.9 and
`keboola.wr-odoo` 0.1.9; `ci-ok` passes. After the Kafka writer is unheld, an extractor-only fix (0.0.7 -> 0.0.8)
also publishes the writer: 0.0.5 -> 0.0.8, with no writer change of its own.

**B. Own version per app; the author decides (`docs/release.md` today).**
Mechanism: none. Scenario: the same `packages/` fix, only the extractor raised (own versions 0.1.8 each, extractor
-> 0.1.9): publish-plan = `keboola.ex-odoo` only; `ci-ok`: 0 errors. A later writer-only fix (writer -> 0.1.9)
ships the `packages/` change too, and its release PR does not show it.

**C. Own version per app plus a blocking check (#462, ADR-0009).**
Mechanism: `ci-ok` fails when some published apps of a folder rise and others do not; the way out is the line
`notReleasedWith: "<released app> <version>"` on the app left behind. Scenario: the same `packages/` fix with only
the extractor raised fails: "keboola.wr-odoo of the same folder stays on 0.1.8 ... raise the version of
keboola.wr-odoo too, or add `notReleasedWith`". An extractor-only fix in `ex-wr-kafka` (own versions 0.0.7 and
0.0.5) fails the same way, although the writer gets nothing new: raise the writer 0.0.5 -> 0.0.6, or add the line.

**D. Option C, counting only files that both images copy.** Read each app's Dockerfile and compare its sources
with the changes since the other app's last release. Built and dropped in #462: it has to guess (build variables,
moved Dockerfiles, `.dockerignore`), and a wrong guess lets a shared change through without a word.

**E. Shared code as a versioned package that each app pins.** A shared change reaches an app only when that app
raises the pin in its own lock file, which its release PR shows. Mechanism: the lock file. Cost: a package build
and registry, and a refactor of every folder with shared code (6 public, 3 private).

**Devil's advocate, per situation:**

| Situation | A: one version | B: own, no check | C: own + check |
|---|---|---|---|
| Shared fix released for one app | all apps get it now, reviewed in this PR | other apps get it later, unreviewed | blocked until all raised or opted out |
| Fix of one app's own code | all apps rebuilt and re-released | only that app | blocked; others raised with nothing new, or opted out |
| One app held (`publish: false`) | held app skipped; when unheld, it jumps to the folder version (simulated: `wr-embeddings-v2`, one app unheld and released: 0.0.7 -> 0.0.23) | held app skipped | held app skipped |
| Apps with different users | users of B get a new image they did not ask for | users of B get the change later, mixed with their own fix | as A, or as B with the opt-out |
| Many apps (`ex-meta`: 3) | one release rebuilds 3 images | each alone | each release needs a decision for 2 more apps |
| Urgent hotfix of one app | ships every app; the only way out is holding the others | fast; may carry an unreviewed shared change | the opt-out line, which today an agent can add and the bot can approve |
| Version numbers | jump for apps with a lower line (0.0.5 -> 0.0.8) | continuous | continuous |
| New app next to a widely used one, the shared change is risky for the old app's users | the old app ships the change now; the way out is a switch (build flag or configuration) that only the new app turns on, or holding the old app | the new app ships alone; the change waits in the old app and ships with its next release, maybe an urgent fix | as B, with an opt-out line that names the release |

## Decision

Proposed: **option A.**

- A folder has one `version`. A release raises it and publishes every app with `publish: true`; `imageFrom` apps
  follow as today. An app has no `version` of its own.
- Mechanism: `tools/release ci-check` fails a PR that adds an app-level `version` (an existing one must leave with
  its folder's migration, below). When no folder has one, the per-app version code leaves `tools/release`.
- The only way to keep an app out of a release is `publish: false` with `liveTag` (held). It is visible in the diff
  and reviewed like any change of `component.yml`. A held app gets no test images and no hotfix, so holding is not
  a shortcut for a quick release.
- Migration: only the 3 private folders. Moving an own-version folder back to one version raises the effective
  version of the apps with a lower line, so the merge publishes them (simulated: Kafka with own versions 0.0.7 and
  0.0.5, then one folder version 0.0.7: publish-plan = writer 0.0.7, `ci-ok` 0 errors). So each folder moves in its
  next release PR, as a release of every app, with CHANGELOG lines that say what each app gets since its live tag;
  never in a metadata-only PR.
- Held apps: unholding is `publish: true` and dropping `liveTag`; the merge publishes nothing, and the next folder
  release ships the app at the folder version. The `ex-wr-kafka` writer is unheld this way after its review.
- ADR-0009 and the check in #462 are then not needed: no folder can release only some of its apps.

Why A: it is the only option where the apps of a folder cannot drift apart without a mechanism to maintain (C gets
the same result with two version models, a check, an opt-out field and an open question who approves it). It is
what all 20 public multi-app folders and 6 of the 9 private ones do already. A shared change is reviewed in the
PR that ships it, not later inside an unrelated release. The cost (untouched apps re-released, version numbers
jump) is visible and predictable; the cost of B and C's opt-out (a change shipped later, unseen) is not.

The strongest case against A is the risky change above. Own versions postpone that risk for the old app; they do
not remove it, because the change ships with the old app's next release, when nobody looks at it. Under A the
same change has to be made safe for the old app before it merges (a switch only the new app turns on), and is
then reviewed and released once for both.

When to revisit: when folders often need to release one app alone (different release cadence, a hotfix while
another app has code that must not ship yet, a new app whose shared change cannot be made safe for the old one).
Then C, or E for a folder that needs it, is the next step.

### Releasing a risky shared change under A

The reason behind own versions was a missing safe way to release a shared change that is risky for one app's
users. What exists today, and what is missing:

| | Exists | Missing |
|---|---|---|
| Keep the change off for the other app | per-app `dockerfile` and `build` settings in `component.yml` (a build flag only one app's image sets, as was done when an app was added next to a widely used one); configuration that only one app offers | nothing checks that a risky change is switched off for the other app; the reviewer has to see it |
| Tests of every app before the merge | `ci` runs the folder's verify on every PR that touches the folder, so all apps' tests run when they exist; test images per branch and app for runs in the platform | 4 of the 6 public folders with one Dockerfile per app and shared code run no tests in CI (`ex-wr-iceberg`, `ex-wr-kafka`, `ex-wr-motherduck`, `wr-embeddings-v2`: no verify profile); for them a release of every app means testing by hand |
| Limit the damage after the merge | staged rollout: an app reaches the stacks in waves; a revert in the Developer Portal moves every wave back ([release](../release.md)) | not every app is staged; a wave moves on by time, stopping it is a manual revert |

So under A, a risky shared change merges only when it is switched off for the apps it must not change yet, or
tested for all of them. Where a folder has no tests in CI, that is the real cost of A, paid when the change is
fresh. Under B and C's opt-out it is paid later, at the other app's next release.

### Judged by one criterion: what must someone remember

The goal of this repository is that nobody has to remember an edge case, and an agent cannot forget one and break
production.

| | What a person or agent must remember | Where it is caught |
|---|---|---|
| A | at merge: whether a shared change is safe for every app of the folder | in the PR that makes the change, while it is fresh; by tests in CI where they exist, else by review |
| B | at every release: which shared changes since each other app's last release still wait in it | nowhere; nothing shows it |
| C | after each opt-out: that the app left behind carries a change it has not shipped; who may approve an opt-out | the check forces a decision at release time; after an opt-out, only the stale line in `component.yml` |

A leaves one judgment, made when the change is fresh and visible in the diff; it turns into a mechanism as the
folders get tests in CI. B leaves the edge case to memory. C leaves it to memory after every opt-out.

### A way out: releasing one app on purpose

A team may want to keep a way out: the apps are released together by default, and releasing only one is a
conscious decision that an agent cannot make by mistake or silently. Three ways to have it:

| | A + hold | A + skip field (new) | C (ADR-0009, #462) |
|---|---|---|---|
| The step | the release PR sets `publish: false` and `liveTag` on the app left out | the release PR adds e.g. `skipRelease: "<folder version>"` to the app left out; publish skips it for that version | the release PR adds `notReleasedWith: "<released app> <version>"` to the app left out |
| Where a reviewer sees it | a `component.yml` line in the diff; no message | a line in the diff and a `ci-ok` warning | a line in the diff and a `ci-ok` warning |
| Can an agent do it silently | yes: an agent writes it, the PR reviewer bot can approve it | yes, the same | yes, the same (open in #462) |
| Side effects | the held app gets no test images and no hotfix until unheld | none | the next release of either app must again raise the other or add a line (simulated: a later writer-only fix fails until the extractor is raised too) |
| At the left-out app's next release | it ships everything since, nothing says so | it ships everything since, nothing says so | it ships everything since; `ci-ok` only warns "remove its `notReleasedWith` line" (simulated) |
| Built | yes | no: new field, publish plan, rule | yes, in #462; own versions already in `tools/release` |

None of them stops the leftover problem: the change not released in the other app ships later, maybe untested,
with an unrelated fix. A way out is safe only with two more mechanisms, in any of the three:

- **A human approves the way out.** A check fails the PR while it has a way-out line and no approving review
  from a person (the PR reviewer bot does not count). Cost (estimate): one GitHub API call in the root CI and a
  rule in `tools/release`; it also closes the open guardrail "an agent releases without a human" for every
  release PR, if applied to all of them.
- **The left-out app's next release names what it carries.** `ci-ok` fails (not warns) until that release PR
  removes the line, and its message lists the commits to the folder since the app's last release, so the
  reviewer sees the old change and tests it. Cost (estimate): a small change in `tools/release`; the tests
  themselves still need the folder's tests in CI.

With one shared version, the way out needs a new field (A + skip). With own versions it exists (#462). Both give
the same behaviour; C needs only the two mechanisms above, A + skip needs them plus new tooling and the migration
of three folders. So a team that wants a way out gets it most cheaply from ADR-0009's model plus these two
mechanisms; what remains of this ADR then is the analysis and those two mechanisms.

## Considered and rejected

- **B, own versions without a check:** a guardrail that is only a doc line; a shared fix ships later, unreviewed,
  with an unrelated release. The argument for B is a bet: the other app's next release, and the testing it then
  needs, may never come (the app is retired or rewritten first). When it does come, it is usually a fix someone
  needs now (the held `ex-wr-kafka` writer is such a case), and testing a change made long before, maybe by
  someone no longer on the team, then costs more than it would have when the change was fresh.
- **C, own versions plus the blocking check (ADR-0009):** in effect it releases the apps together like A, but keeps
  two version models and adds a check, an opt-out field, stale opt-out lines and an open approval rule. Its gain
  over A is continuous version numbers per app, which no contract needs: the platform runs the tag the Developer
  Portal sets, and old tags stay in ECR. With the opt-out used, the drift of B comes back.
- **D, count only shared files:** guesses from Dockerfiles; a wrong guess misses a shared change silently.
- **E, shared code as a pinned package:** the cleanest separation, but a package pipeline and a refactor of 9
  folders for a problem that one version already removes. Worth it only for a folder that must release its apps
  alone often.
- **Split folders whose apps share no code (`ex-wr-motherduck`):** each app then has its own folder and version.
  Not needed for this decision; the cost of keeping it is one extra image build per release.

## Consequences

- Easier: one number per folder, nothing to check, one CHANGELOG that lists what ships; a shared change is
  reviewed in the release PR that ships it.
- Harder: every release rebuilds every published app of the folder. An app with no change still gets a new image,
  and a floating base image (`python:3.12-slim`) or unpinned dependencies (`ex-wr-kafka`: `mock`, `freezegun`) can
  change it. Follow-up: pin base images and lock dependencies in folders whose apps have different users.
- Harder: every release has to be tested for every app it ships. Where an app has no automated tests that run
  in CI (`ex-wr-kafka` has none, its writer tests run only by hand against a local Kafka), that is manual work on
  each release, which the team named as the practical reason to release one app alone (days of testing that did
  not fit the priorities). B does not remove that work; it moves it to the other app's next release, often an
  urgent fix. Follow-up: tests in CI for every app of a folder with shared code, so a release of all apps costs a
  green check instead of days.
- Helps: the staged rollout (see "Releasing a risky shared change under A") lowers the risk of re-releasing an
  app with no change of its own. It does not replace the tests, and a late rollback stays hard.
- Follow-up: tests in CI for `ex-wr-iceberg`, `ex-wr-kafka`, `ex-wr-motherduck` and `wr-embeddings-v2`; a check
  that every release has its CHANGELOG section (today a bare version raise passes `ci-ok`, so the migration above
  would publish an app without one).
- Version numbers of apps with a lower line jump to the folder version. CHANGELOG lines name the app when a change
  touches only one app, so users of the other app can see that nothing changed for them.
- An urgent fix of one app ships every published app of its folder.
- After acceptance: `docs/release.md` ("Several apps, own versions", the `apps[]` field table, guardrails) is
  rewritten, the `ci-check` rule is added, and the 3 private folders move at their next release.
