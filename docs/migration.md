# Migration into the monorepo

Components moved here from their own GitHub repos as snapshots, without git history. The old repos keep the
history. Do not refactor component code as part of an import. The old repos are archived; since 2026-11-12 releases come
only from here ([release](release.md)).

`catalog.json` records, per folder, the source repo, the source commit of the snapshot and the Developer Portal
apps. Release data lives in each folder's `component.yml` ([release](release.md)).

## The migration check

A folder is a snapshot of its old repo, and the image customers run was built there, often long ago. A snapshot
can lack files, build into a different image than the released one, have tests that CI does not run, or be ahead
of or behind what is live. Nobody knows until someone looks.

`monorepo_migration: checked` in a folder's `component.yml` says someone looked. A folder without the line is
only shown as not checked; it never blocks a change or a release, so a support fix never waits for an adoption.

- Adoption is not the task of an agent working on something else. An autonomous session skips it. In a session
  with a human, offer the check when the folder has no line; the human says yes or no (no for an urgent fix).
- The procedure is the team skill `migration-check`
  ([private instructions](../agents/README.md#private-instructions-component-factory-members)), a helper that
  covers many checks at once.
- Add the line only in a PR whose description lists every check of the procedure with its evidence. Whoever
  adds it vouches for all of them; a check that was not done means no line.

## Folder naming

`<prefix>-<slug>`, lower-case, `-` only. The slug is the main Developer Portal app ID without the vendor
(`kds-team.ex-hubspot` -> `ex-hubspot`); old prefixes (`component-`, `kbc-`, `keboola-`) are dropped.

| Dev Portal type | prefix |
|---|---|
| extractor | `ex-` |
| writer | `wr-` |
| extractor + writer | `ex-wr-` |
| application, data-app | `app-` |
| processor | `processor-` |

If two vendors use the same slug, the `kds-team` one gets a `-kds` suffix. One folder can serve many apps
(`ex-wr-kafka` serves `keboola.ex-kafka` and `keboola.wr-kafka`); look app IDs up in `component.yml`, never guess
them from the folder name.
