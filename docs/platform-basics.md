# Platform basics for component authors

How the Keboola platform runs a component and what that means for the code. Each section gives the rules that change
how you write code, then the published page. The published pages win on details; sections marked *our convention*
are this repo's own standard. Contract context: [architecture](architecture.md) (Common Interface).

## The `/data` folder and `config.json`

The platform starts your container, mounts `/data`, runs it, and uploads what you leave in `/data/out`.

- Layout: `config.json`, `in/tables/`, `in/files/`, `in/state.json`, `out/tables/`, `out/files/`, `out/state.json`.
  Locally the data dir can differ; read it from the library, never hardcode `/data/`.
- Everything under `out/tables/` is uploaded as a table, mapped or not. Write scratch files to `/tmp/`.
- Mapped input files arrive as `in/files/<fileId>_<originalName>` with a `.manifest` sidecar. Find them by glob,
  exclude `.manifest`, and raise `UserException` on zero or many matches. Never hardcode a file name.
- Read configuration into a typed model and fail fast on missing required values.

Published: https://developers.keboola.com/extend/common-interface/folders/ and
https://developers.keboola.com/extend/common-interface/config-file/

## Configuration rows

- With rows, the platform merges the root `parameters` with each row's `parameters`. The component always gets one
  merged `config.json`; it never sees the split. Test fixtures have the same merged shape.
- Rows run one after another in `rowsSortOrder`, each with its own input mapping, run and output mapping.
  With parallelism the platform starts several containers of the same image, each with its own merged config.
- Disabled rows (`isDisabled: true`) are skipped on a full run, but run when listed explicitly by id.
- Keep `storage.input.tables` on the row. A root-level input mapping is added to every row and taints multi-row runs.
- A non-empty `configurationRowSchema.json` in `component_config/` marks a row-based component.

Published: https://developers.keboola.com/extend/common-interface/config-file/ and
https://developers.keboola.com/extend/component/ui-options/configuration-schema/

## State and incremental loads

- `in/state.json` holds the state of the last run; whatever you write to `out/state.json` is stored for the next.
  With rows each row has its own state and the root state is unused. Nothing is shared between rows of a job.
- State is not locked: concurrent runs of one configuration overwrite each other (last writer wins).
- Our convention: capture the watermark before the fetch, persist it only after a successful write, store it as
  UTC ISO-8601. Capturing after the fetch loses records changed during the run; persisting before the write lets a
  crash move the cursor past unwritten data.
- Our convention: when stored state wins over an edited config value (for example a saved position over a new start
  date), log that the config value is ignored. A silent override reads as a platform bug.
- A forward-only watermark has no re-pull path. Where corrections or backfills matter, use a date window (below).

Published: https://developers.keboola.com/extend/common-interface/config-file/

## Exit codes and `UserException`

- Exit `0` is success. Exit `1` is a user error and its message is shown in the UI. Any code above `1` is an
  application error: the message is hidden from the user and logged internally.
- Raise `UserException` (python-component library) for anything the user can fix: bad credentials, missing
  permissions, invalid config. Let unexpected errors surface as application errors.
- Only the exit code fails a job, never the log level. A per-item `try/except` that logs and continues gives a green
  job with missing data, and loses it for good if state also advances. Raise, or count failures and exit non-zero
  after the loop.

Published: https://developers.keboola.com/extend/common-interface/logging/ and
https://developers.keboola.com/extend/component/implementation/

## Encrypted `#` keys

- Any config key starting with `#` is encrypted when the configuration is saved. The running component receives the
  plaintext; the ciphertext (`KBC::...Secure::...`) never reaches your code.
- The prefix sets the scope: `KBC::ProjectSecure::` works in one project, `KBC::ConfigSecure::` for one
  configuration, `KBC::ComponentSecure::` across projects for that component. Copying a configuration
  can break values of a narrower scope.
- Name secret fields `#name` in schemas and sample configs. Never log the decrypted value.

Published: https://developers.keboola.com/overview/encryption/

## Output mapping and manifests

- Incremental load decides how rows land. `incremental: false` overwrites the table every run.
  `incremental: true` with a primary key upserts. `incremental: true` without one appends forever.
- `write_always: true` on an output mapping entry uploads it even when the job fails. Use it for checkpoint or audit
  tables; without it a failed job writes nothing.
- Sliced tables (a folder of parts such as `out/tables/x.csv/part01`) must have no header rows. Declare the columns
  in the manifest or output mapping.
- Manifests describe each output table (primary key, columns, destination, incremental). Write one per table.

Published: https://developers.keboola.com/extend/common-interface/manifest-files/ and
https://developers.keboola.com/extend/component/tutorial/output-mapping/

## Default bucket

- A component registered with a default bucket writes all output tables to `in.c-<componentId>-<configId>`.
  A `destination` in the output mapping or manifest is then silently replaced. Do not rely on a hardcoded one.
- Debugging "table in the wrong bucket": check the Developer Portal setting first.

Published: https://developers.keboola.com/extend/common-interface/folders/

## Native data types

- The platform sets `KBC_DATA_TYPE_SUPPORT` to `none`, `hints` or `authoritative`. It is absent when the project
  has no native types: treat absent as legacy.
- Legacy (`none`, `hints`): `columns` plus `column_metadata` with `KBC.datatype.basetype`.
  `authoritative`: a `schema` with `data_type.base.type`. The python-component library picks the format for you; do
  not hand-write only one.
- `authoritative` is sent only when the component's `dataTypeSupport` property in the Developer Portal says so.
  Until then a `schema` manifest is downgraded to hints. The property and the code must agree.
- A `schema` manifest assumes no header row. If you write a header, pass `has_header=True`, or Storage loads the
  header text as data and fails on typed columns. Local tests diff files and cannot catch this.
- A source's declared type can lie (`INT` columns holding `N/A`). Emit native numeric or boolean only for types
  checked against real rows. Otherwise use `date` and `timestamp` for dates and `STRING` for the rest.
- Clamp declared decimal precision and scale to the backend maximum (38 digits); an oversized value fails every
  row of the import.
- An empty value in a nullable typed column loads as NULL. A NOT NULL column (such as a key) needs a value.
- Check the manifest, the write path and a real platform run together: only Storage enforces the types.

Published: https://help.keboola.com/storage/tables/data-types/ and
https://developers.keboola.com/extend/common-interface/manifest-files/

## Environment variables

The platform injects them; the library maps them to `EnvironmentVariables`. Absent means `None`, not empty.

- Always set: `KBC_DATADIR`, `KBC_RUNID`, `KBC_PROJECTID`, `KBC_STACKID`, `KBC_CONFIGID`, `KBC_CONFIGVERSION`,
  `KBC_COMPONENTID`, `KBC_COMPONENT_RUN_MODE` (`run` or `debug`; use it for verbose logging).
- Set only in context: `KBC_CONFIGROWID` (when a row runs), `KBC_BRANCHID`, `KBC_DATA_TYPE_SUPPORT`.
- Behind Developer Portal flags: `KBC_TOKEN` and `KBC_URL` need `forward_token` (Keboola approves it);
  `KBC_PROJECTNAME`, `KBC_TOKENID`, `KBC_TOKENDESC` need `forward_token_details`; `KBC_LOGGER_ADDR` and
  `KBC_LOGGER_PORT` need GELF logging. Without the flag they are absent: handle `None`.
- `KBC_CONFIGID` is not always a real id: a job started with inline configuration data gets a hash. Do not pass it
  to the Storage API unchecked.
- A component cannot tell a development branch from the default branch by `KBC_BRANCHID`. Do not build a guard on it.

Published: https://developers.keboola.com/extend/common-interface/environment/

## Extraction modes: load type and fetch mode (our convention)

Two independent settings. Load type decides how rows land in Storage. Fetch mode decides which rows you ask the
source for. New extractors keep merging them into one; do not.

| Axis | Field | Values |
|---|---|---|
| Load type | `destination.load_type` | `full_load` (manifest `incremental: false`), `incremental_load` (`true`) |
| Fetch mode | `source.fetch_mode` | `full_fetch`, `incremental_fetch`, `date_window` |

- Default `load_type` is `incremental_load`, and the primary key is what makes it an upsert.
- Pick the fetch mode by what the source API can answer. "Changed since X" (filter, change feed, cursor) is
  `incremental_fetch`. "Data for period X to Y" is `date_window`. Neither is `full_fetch`. If only one mode is
  possible, omit the field and say why in the spec; do not ship a one-option picker.
- `incremental_fetch` is stateful: `last_fetched_value` in state, with an optional `source.lookback` and a
  `source.fetch_field` (explicit, since `updated_at` and `created_at` give different data).
- `date_window` and `full_fetch` are stateless: re-runs and backfills are deterministic.
  `date_window` has `source.date_start` and `source.date_end` as a pair, free-text strings parsed with `dateparser`
  (`5 days ago`, `yesterday`, `YYYY-MM-DD`). Labels are Date Start and Date End.
- All four combinations are valid:

  | Load type | Fetch mode | Result |
  |---|---|---|
  | full | full fetch | Mirror: only this combination propagates upstream deletes |
  | incremental | full fetch | Refresh by upsert (needs a key); deletes stay |
  | incremental | incremental fetch or date window | Accumulate (needs a key): the classic extractor |
  | full | incremental fetch or date window | Delta table: only this run's slice; say in the spec it is intended |

- Two fields, two pickers; never one dropdown. Never infer a mode from which fields are filled.
  Fetch fields depend on `fetch_mode`, never on `load_type`.
- `lookback` is a duration always subtracted from the watermark: `watermark - |value|`. Accept a bare duration
  (`2 days`), strip a trailing `ago` and any sign. Feeding `20 minutes ago` to a date parser shifts the bound
  forward and skips data silently. Test that the bound is earlier than the watermark for every cursor type.
  Lookback re-fetches overlapping rows: it fits incremental load with a key, and appends duplicates without one.
- Never split a period-rollup resource (one aggregate row per entity for the whole period) into sub-windows.
  Each part returns partial totals that overwrite each other on upsert. Bound its memory another way.
- Enforced in design and review only: the spec names the pairing and the API evidence, the review checks that the
  pickers are separate, that incremental load has a key, and that a delta table is deliberate.

Published (manifest flags behind load type):
https://developers.keboola.com/extend/common-interface/manifest-files/
