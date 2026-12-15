# Migration into the monorepo

Components moved here from their own GitHub repos as snapshots, without git history. The old repos keep the
history. Do not refactor component code as part of an import. The old repos are archived; since 2026-11-12 releases come
only from here ([release](release.md)).

`catalog.json` records, per folder, the source repo, the source commit of the snapshot and the Developer Portal
apps. Release data lives in each folder's `component.yml` ([release](release.md)).

## Adoption flags

A folder is a snapshot of its old repo, and the image customers run was built there, often long ago. A snapshot
can lack files, build into a different image than the released one, have tests that CI does not run, or be ahead
of or behind what is live. Nobody knows until someone looks.

What a person decided about it is stored in the folder's `component.yml`, one flag per group of checks. What a
tool can compute (build, start, lock file, held folder, live tag, Developer Portal, secret sources) gets no flag.

```yaml
monorepo_migration:
  files: decided
  old_prs: open
```

| Flag | `decided` means: every check of the group was done, and each finding has a merged fix or a written decision |
|---|---|
| `files` | Every file of the old repo at the snapshot commit (`catalog.json`) is on `main`, or left out on purpose (why). The old repo has no change after the snapshot that `main` lacks. |
| `old_prs` | Every open pull request and every branch ahead of the default branch in the old repo, by a person (not a dependency bot), has a decision: taken over here (which PR) or dropped (why). A branch whose last commit is more than a year older than the snapshot is abandoned. |
| `tests` | CI runs the folder's tests, not fewer than the old CI ran; lint does not stop them; every variable they read is declared in `ci:`; their credentials work; a failing test is fixed or explained; every check weakened since the import (`skip`, `noqa`, `ignore`, `deselect`, `\|\| true`, a removed test) has a written reason. |

- **Values.** `decided`, or `open`: a finding still waits for a decision. No flag: nobody recorded anything.
  Nothing else (no `done`, no `checked`). The earlier single line `monorepo_migration: checked` becomes the map,
  with `decided` for each group its PR gave evidence for.
- **Fill it when you check.** A PR that checks or fixes a whole group in a folder sets its flag to `decided`, also
  when nothing was found: the flag is the record that someone looked. A finding you cannot settle in the PR: `open`.
  A check you did only partly sets nothing.
- **Never delete a flag.** The only changes are `open` -> `decided`, and `decided` -> `open` when a decision turns
  out wrong (say why in the PR). A deleted `open` would look like "nothing to decide".
- **Evidence in the PR description**, in a section `## Adoption`: one line per changed flag with the result of each
  check of its group. Only counts and categories ("2 branches: abandoned; 1 PR: taken over in #12"), never names of
  old branches or pull requests: they can hold internal ticket numbers. Whoever sets `decided` vouches for it.
- **Never a gate.** A flag that is `open` or missing never blocks a change, a release or a bot; it is only shown.
  Adoption is not the task of an agent working on something else: an autonomous session skips it. In a session with
  a human, offer to check a group when it is cheap; the human says yes or no (no for an urgent fix).
- The team skill `migration-check`
  ([private instructions](../agents/README.md#private-instructions-component-factory-members)) is a helper that
  checks all groups at once and fills the flags. Decision: [ADR-0011](adr/0011-adoption-flags-in-component-yml.md).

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
