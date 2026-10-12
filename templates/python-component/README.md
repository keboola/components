# {{title}}

Keboola {{type}} (`{{app_id_full}}`). Replace this text with what the component does.

## Configuration

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `greeting` | string | yes | Text written to every output row (example: replace). |
| `repeat` | integer | no, default 1 | How many rows to write. |
| `debug` | boolean | no | Verbose logging. |

The form is `component_config/configSchema.json`; the typed model is `src/configuration.py`. A secret parameter
starts with `#` so Keboola encrypts it.

## Output

`greetings.csv`, incremental, primary key `id`.

## Development

Put a `config.json` in `data/`, then run the component or the checks in Docker:

```bash
docker compose run --rm dev      # run the component against ./data
tools/component verify {{folder}}  # from the repository root: build, ruff, ty, tests
```

Tests are datadir cases in `tests/functional/<case>/` (`source/data` in, `expected/data/out` out). Change a
dependency with `uv add <package>` and commit `uv.lock`. A release is a separate PR that raises `version` in
`component.yml` ([release model](../../docs/release.md)).
