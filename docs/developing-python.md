# Developing Python components

How we build and extend a Python component. Names and layout follow
[`templates/python-component/`](../templates/python-component); read its `src/` next to this page. A new component
comes from `tools/component new` ([standards](component-standards.md)). Platform behaviour (data folder, state,
manifests, exit codes, `#` keys) is in [platform-basics](platform-basics.md) and is not repeated here. Form and UI
work is in [config-ui](config-ui.md), portal properties in [developer-portal](developer-portal.md), tests in
[testing](testing.md).

Published: https://developers.keboola.com/extend/component/implementation/python/ and
https://github.com/keboola/python-component

Work inside one folder, `components/<folder>/`, and use its own toolchain (`tools/component info <folder>`). An old
component keeps its own style; the rules below are for new code and for components already at the target. Never
restructure an old component as a side effect of a feature ([standards](component-standards.md), rule 3).

## Layout

```
components/<folder>/
  src/component.py        # entry point: Component(ComponentBase), run(), sync actions
  src/configuration.py    # typed configuration (pydantic)
  src/client.py           # API client, only when the API is non-trivial (below)
  component_config/       # portal properties and schemas
  tests/                  # tests/functional/<case>/{source,expected}
  component.yml  CHANGELOG.md  pyproject.toml  uv.lock  Dockerfile  docker-compose.yml
```

- `component.py` starts the run (`Component().execute_action()`), maps exceptions to exit codes, and orchestrates.
  It holds no HTTP details and no schema definitions.
- The platform creates `data/in`, `data/out/tables` and `data/out/files`. Never call `mkdir` for them.
- Always open files with `encoding="utf-8"`, and CSV files with `newline=""`.

## Orchestration in `run()`

`run()` reads like a table of contents: parse the configuration, load state, fetch, write, save state. Each step is
a small, well-named private method. When a block needs a comment to explain what it does, extract it and let the
method name say it.

```python
def run(self) -> None:
    params = Configuration(**self.configuration.parameters)
    state = self.get_state_file()
    rows = self._fetch(params, state)
    self._write_table(rows)
    self.write_state_file(self._next_state(rows))
```

- Type hints on every function. Methods that never touch `self` are `@staticmethod`.
- The template's `run()` is a short example; once the work grows past about 30 lines, split it as above.
- Check: `tools/component verify <folder>` runs ruff and `ty`, which catch most of this.

## Typed configuration

One pydantic model per group of related fields, composed into `Configuration` (see `src/configuration.py`).

- Parse once and pass the object down. Never read `self.configuration.parameters["x"]` in several places.
- Required values with no default fail the run before any work starts. The template's `__init__` turns
  `ValidationError` into `UserException`.
- Raise `UserException(...) from None` and build the message from `err['loc']` and `err['msg']` only. The chained
  error would print the input values, secrets included.
- A secret field uses an alias: `api_token: str = Field(alias="#api_token")`, with `populate_by_name=True`.
  Never log it or put it in an exception message.
- Use `str, Enum` for fixed choices and `@computed_field` for derived values (for example `incremental` from
  `load_type`), not repeated comparisons in the logic.
- With config rows the model sees one merged `parameters` dict. Do not read root and row parameters separately and
  do not branch on "root versus row" ([platform-basics](platform-basics.md#configuration-rows)).

### Sync actions and partial configuration

A sync action (for example test connection or list columns) starts the component with whatever the form holds
right now, often an incomplete configuration. Rules:

- Build `Configuration` where it is needed, not in `__init__` of every action. Or give every field that not every
  action needs a safe default (`""`, `None`) and check it in the method that uses it.
- Never put a validator that rejects an empty value on a field filled by a dropdown or button action.
- Keep `required` in the schema to what every action needs. Fields needed only for the real run are checked at the
  start of `run()` with a clear `UserException`.
- A sync action that needs only the input mapping reads `self.configuration.tables_input_mapping`, which exists
  even when the parameters are incomplete.
- Mark the method with `@sync_action("name")` from `keboola.component.sync_actions`. Schema side:
  [config-ui](config-ui.md#selects-and-buttons-backed-by-sync-actions).

## API client split

Put the API in `src/client.py` when it has several endpoints, authentication, retries or rate limits, or when the
code would pass about 100 lines. A single `requests.get` stays in `component.py`.

- The client takes plain arguments (base URL, token, timeout), not the whole `Configuration`. It returns data
  (dicts, dataclasses, iterators) and knows nothing about tables, state or manifests.
- The component creates the client from the typed configuration and uses it in `run()`.
- Make every request pass a timeout. Retry only errors you know are transient (timeouts, `429`, `5xx`) with
  exponential backoff and a cap; never retry a bad request or a failed login.
- Map failures to the right exit code in the client: a bad credential or a `4xx` the user caused raises
  `UserException` with a clear message and the status code. A `5xx` after the retries is not the user's fault, so
  let it surface as an application error.
- A client holding a resource (browser session, connection pool) is closed in `finally`.
- Page through results lazily with a generator, so memory stays flat on large sources.

## Reading and writing tables

- Stream, never load a whole table: read input with a generator and write output row by row.
- Strip NUL characters when reading user data (`line.replace("\0", "")`). Raise the CSV field limit once per
  process (`csv.field_size_limit(2**31 - 1)`): one huge field fails real data, and test data never hits it.
- Create outputs with `create_out_table_definition(name, schema=..., primary_key=..., incremental=...)`, write the
  CSV to `table.full_path`, then `write_manifest(table)`, as the template does. Without a header row the manifest
  names the columns.
- Give every output table an explicit primary key when `incremental` is true; without one it appends forever.
  Details and native types: [platform-basics](platform-basics.md#output-mapping-and-manifests).
- Let the default bucket rule decide the destination; do not hardcode a bucket
  ([platform-basics](platform-basics.md#default-bucket)).
- Write scratch files to `/tmp`, never to `out/tables`.

## Incremental loads and extraction modes

Load type (how rows land) and fetch mode (which rows you ask for) are separate settings, with separate pickers in
the form. The rules, the four combinations and the `lookback` pitfall are in
[platform-basics](platform-basics.md#extraction-modes-load-type-and-fetch-mode-our-convention). In code:

- Model them as two enums in `configuration.py`: `LoadType` on the destination group, `FetchMode` on the source
  group. Do not add a validator that rejects a combination; each one is valid.
- Read the watermark from state, take the new one before the fetch, and write it only after the output is complete.
  A first run without state fetches everything.
- Keep the state small and flat: `{"last_fetched_value": "<UTC ISO-8601>"}`. Never keep secrets or rows in it.
- When state wins over an edited config value, log that the config value is ignored.

```python
state = self.get_state_file()
since = state.get("last_fetched_value")          # None on the first run
started = datetime.now(timezone.utc).isoformat() # taken before the fetch
...                                              # fetch since `since`, write the table and manifest
self.write_state_file({"last_fetched_value": started})
```

## Writers

A writer reads mapped input tables and pushes rows to an external system.

- Get the mapped tables with `self.get_input_tables_definitions()`. Raise `UserException` when none is mapped, or
  when a named table is not among them. Match by `Path(table.full_path).stem`.
- Read the header once, then stream the rows with a generator. Do not keep a file handle open across the whole run.
- Send rows in batches (`itertools.islice` in a loop). Make `batch_size` a configuration field with a default of
  about 1000: systems differ in payload and timeout limits.
- Column mapping is a filter: build a source-to-destination lookup, drop unmapped columns, keep the file order, and
  pass the data through when no mapping is set. Show it in the form as a table with a select fed by the input
  mapping metadata ([config-ui](config-ui.md)).
- A "load columns" sync action preserves what the user already mapped, and returns the full parent object because
  the form merges a response shallowly at the top level.
- Count failed rows and exit non-zero after the loop, instead of logging and moving on
  ([platform-basics](platform-basics.md#exit-codes-and-userexception)).
- The Storage API token and URL come from `self.environment_variables` (`token`, `url`), never `os.environ`. They
  exist only when the component is registered to receive them; handle `None` with a `UserException`.

## Errors and logging

The template shows the whole mapping in `src/component.py`:

| Case | What the code does | Exit |
|---|---|---|
| The user can fix it (config, credentials, missing input) | raise `UserException("clear message")` | 1 |
| Anything else | let it reach `logger.exception(...)` in the entry point | 2 |

- Write the message for the user: what is wrong and what to change. No stack traces, no secrets, no tokens.
- Use the standard `logging` module; the library configures it. Do not `print` errors and do not add a handler.
- Log what the run did, not every step: one `info` line for counts and ranges, `debug` for detail. Honour the
  `debug` option in the configuration; the template raises the level when it is on.
- Never wrap a loop item in a bare `except` that logs and goes on. A green job with missing data is the worst
  failure.

## Design defaults

Apply the default, say it in one line in the PR, and change it only when the stated condition holds.

| Decision | Default | Deviate when |
|---|---|---|
| Several independent objects (tables, endpoints) | config rows, one row per object | one object, or fetched together |
| Where parameters live | credentials and global options at config level, per-object options on the row | none |
| Secrets | `#` key, in the schema and the model | never |
| Credential check | a test-connection sync action | no way to check without a real run |
| Choosing an object, field or dataset | a sync-action select | the API cannot list them: free text |
| Extraction mode | two pickers, load type and fetch mode | the source supports only one fetch mode |
| Output tables | explicit primary key and column schema in the manifest | none |
| Output bucket | the default bucket rule, no hardcoded name | none |
| API code | a client module and a thin `run()` | a single trivial call |

A multi-select inside a row (such as columns) is fine. Object-level choices belong on rows: each row can be
disabled, run and retried alone, and has its own state.

## Run it locally

```bash
tools/component verify <folder>   # lint, types and tests in the component's container
```

To run the component itself, put a `config.json` in the folder's `data/` directory and use the compose service the
template ships:

```bash
docker compose run --rm dev       # runs src/component.py with KBC_DATADIR=/data
```

- Keep `data/` out of git, with a realistic `config.json` of your own. Delete leftover sample files from a scaffold.
- A sync action runs the same way: add `"action": "<name>"` to `config.json`.
- Some code needs a Storage token (a sync action that reads table metadata). Set `KBC_TOKEN` and `KBC_URL` in the
  environment or the folder's `.env`; never commit them. The URL is that of your project's stack. In the platform
  they are present only when the component is registered to receive them ([platform-basics](platform-basics.md#environment-variables)).
- To test in the platform, use the image tag flow in [testing](testing.md).

## Code quality

- `ruff format` and `ruff check` clean, at line length 120; `tools/component format --changed` fixes most of it.
- No type warnings. A warning that a method "may be static" means `@staticmethod`.
- Comments say why, not what. A comment that narrates the next line is deleted; a better name replaces it.
- One component per PR with a line under `## Unreleased` in its `CHANGELOG.md`; never change `version`
  ([release](release.md)).
