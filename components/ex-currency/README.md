# ECB Currency Rates

Keboola extractor `keboola.ex-currency`. It copies one prepared table of ECB exchange rates (EUR, USD or GBP base
currency to about 40 other currencies, every working day since 4 January 1999) into the user's project.

The rates are not fetched here: a transformation in Keboola's shared data project on each source stack keeps them
up to date (about 16:03 CET on working days). The stack parameters of the app (`image_parameters.storage_url`,
`image_parameters.#storage_token`) point to that project; the US project serves `connection.keboola.com` and the
GCP and Azure stacks, the EU project serves `connection.eu-central-1.keboola.com`.

## Configuration

| Parameter | Type | Required | Meaning |
|---|---|---|---|
| `dataset` | string | yes | Source table: `in.c-ex-currency.rates` (EUR), `in.c-ex-currency.rates-usd` (USD) or `in.c-ex-currency.rates-gbp` (GBP). Any other value fails with "Dataset ... is not a known dataset." |

The form is `component_config/configSchema.json`; the typed model is `src/configuration.py`.

## Output

One CSV in `out/tables/` named after the source table (`rates`, `rates-usd`, `rates-gbp`), with a header row and no
manifest, so the platform's default bucket decides the destination (`in.c-keboola-ex-currency-<config id>`).
Columns: `id`, `date`, `fromCurrency`, `toCurrency`, `rate`, `source`. The file is the Storage export of the
source table as it is; it matches byte for byte what the PHP version 1.1.1 wrote (checked on 2026-11-04 for all
three tables, see keboola/components#135). The export is requested uncompressed, like 1.1.1 did: Storage caches
exports per option set, and a compressed export of the same snapshot can list its slices in another order.

## Memory

The app runs with 100 MB. `src/storage_export.py` calls the Storage API with `requests` and streams the export
slices from S3 one at a time with botocore, so the peak stays at about 73 MB whatever the table size (measured with
a hard 100 MB container limit on all three tables). Do not switch to the full Storage client (`kbcstorage`): it
imports the AWS, Azure and GCP SDKs (77 MB before any download) and downloads large slices in parallel threads,
which is killed at 100 MB. Only S3 is supported, because both source projects live on AWS stacks.

## Sync action

`list` returns the three data sets with their names and descriptions (the old curated-data listing, now fixed).

## Development

Put a `config.json` in `data/`, then run the component or the checks in Docker:

```bash
docker compose run --rm dev      # run the component against ./data
tools/component verify ex-currency  # from the repository root: build, ruff, ty, tests
```

Tests are VCR datadir cases in `tests/functional/<case>/`, recorded from `tests/setup/configs.json` against 20-row
copies of the three tables in a CF test project. Record with a read-only token of that project in `secrets.json`
(`{"image_parameters": {"storage_url": "...", "#storage_token": "..."}}`) and **`--freeze-time auto`**: the default
frozen clock signs the S3 download of the export with a time before the temporary credentials were issued, and S3
answers 403.

```bash
uv run python -m keboola.datadirtest scaffold --secrets secrets.json --freeze-time auto --regenerate
```

A release is a separate PR that raises `version` in `component.yml` ([release model](../../docs/release.md)).
