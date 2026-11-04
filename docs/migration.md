# Migration into the monorepo

Components moved here from their own GitHub repos as snapshots, without git history. The old repos keep the
history. Do not refactor component code as part of an import. Until a component's CI moves here, its old repo still
deploys it, so a change made here does not reach the platform yet.

`catalog.json` records, per folder, the source repo, the source commit of the snapshot and the Developer Portal
apps. Release data lives in each folder's `component.yml` ([release](release.md)).

## What an import hits in the gate

An import adds every line of the folder, so `tools/component compat --changed` scans all of it for secrets. Sample
and fixture `#` values fail it: about 5 findings per folder in a sample of 40 (about 3 once obvious placeholders
such as `demo` stopped counting; most come from the old template's sample OAuth block). The check never prints the
values. A human decides per folder: clean the fixtures (replace values with placeholders such as `dummy` or
`<token>`), or add `<path-glob> <category>` lines to `tools/cassettes.allow`. A real value is rotated, never allowed.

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
