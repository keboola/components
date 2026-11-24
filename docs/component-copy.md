# Component copy

How a component describes itself to users: the three description files in `component_config/` and the README.
The same layout on every component, so a user (or Kai) finds the same fact in the same place everywhere and can
compare two components side by side. The model is Fivetran's connector pages, checked on 2026-11-24: one fixed
Features table on every connector, then fixed sections (ADR-0007).

Where each text shows, and the rules for `shortDescription`, are in [Developer Portal](developer-portal.md#descriptions).
This page adds the Features table and the README layout.

## Features table

Every extractor and writer has this table in its `component_long_description.md`, right after the first paragraph,
and the same table under `## Features` in its README. Same rows, same order, on every component.

| Feature | Supported | Notes |
|---|---|---|
| Incremental fetch | Yes / No / Partly | How the next run knows where to start (column, date, CDC, state). Sources only. |
| Incremental load | Yes / No / Partly | What happens to existing rows: updated by primary key, appended, or replaced. |
| Deleted records | Yes / No / Partly | Whether deletes at the source reach Storage, and how (column, CDC, full load only). |
| Custom data | Yes / No / Partly | Custom objects, fields or queries the user can add. |
| Authentication | — | The method in the user's words: OAuth, API token, user and password, service account key. |
| Network | — | `No setup needed`, `SSH tunnel available`, or the IPs and ports to allow. |
| Typed tables | Yes / No | Whether output tables carry real data types (Developer Portal `dataTypeSupport`). |
| Development branches | Yes / No / Partly | Whether a branch run is safe; say when it writes to the real target. |

- Write the row out with `No` when a feature is missing; never drop a row. The fixed rows are what makes two
  components comparable.
- Writers: `Incremental fetch` is `—`; `Incremental load` describes the target table.
- Applications and processors skip the table.
- Every cell comes from the README, the configuration schema, the code or the Developer Portal record. What these
  do not answer is asked in the PR, not guessed.

### What can be filled from data

Checked on the 318 public apps of both monorepos (2026-11-24):

| Row | Source | Reliable |
|---|---|---|
| Typed tables | Developer Portal `dataTypeSupport` | yes, all apps |
| Development branches | Developer Portal `features` (`dev-branch-configuration-unsafe`, `dev-branch-job-blocked`) | yes, all apps |
| Authentication | `genericDockerUI-authorization` in `uiOptions` (OAuth), else `#` fields in the schema | method yes, wording by hand |
| Incremental load | schema keys such as `incremental`, `load_type` | good |
| Network | schema keys with `ssh` | good; no key does not mean no network setup |
| Incremental fetch, Deleted records, Custom data | schema keys | hints only: read the code |

The release stage is not a row: the UI already shows it as a badge from `appInfo.beta` and `appInfo.experimental`.

## Check and draft

```bash
tools/component copy <folder>        # check an adopted folder: rows, values, README table, Prerequisites
tools/component copy --changed       # the folders this branch changes
tools/component copy --all --summary # how many folders have adopted the layout
tools/component copy --draft <folder>   # a table with what the repo settles and `?` everywhere else
```

A folder counts as adopted once its long description has the table; before that it is reported and never fails,
so the layout rolls out one component per PR. The check refuses `?`, so a draft cannot be merged unfilled.
Tests: `tools/tests/test_copy_check.py`.

## README layout

Sections in this order. Existing content is kept: it moves under the matching heading or stays below
`## Configuration`.

1. `# <Name>` and one sentence on what the component does.
2. `## Features`: the table above.
3. `## Prerequisites`: five items, always these names, in this order:
   `Account and plan`, `Access`, `Permissions`, `Network`, `Set up first`. Write `No network setup needed.` rather
   than leaving the item out.
4. `## Setup`: numbered steps, one subsection per authentication method when there are several. Name UI controls
   as the UI shows them.
5. `## Sync overview`: first run, later runs, deletes, limits of the API (page sizes, result caps, rate limits).
   For a component with several objects, one short paragraph per group of objects.
6. `## Output tables` (when known): table names, primary keys and what each holds.
7. `## Configuration`: the parameter reference, as it is today.
8. `## Troubleshooting` (optional): the questions users ask, as headings.
9. `## Development`: as today.

Changes are in the folder's `CHANGELOG.md`; the README does not repeat them.

## Long description layout

```markdown
<What the component loads, in one paragraph.>

| Feature | Supported | Notes |
|---|---|---|
| ... the eight rows ... |

<How fetching and loading work, one paragraph.>

What you need before you start is in the component's README.
```

No images in the three description files: the UI renders them, but an agent cannot read them and six of the
eleven in use today are broken. Pictures stay in the README.
