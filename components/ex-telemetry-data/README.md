# Telemetry data Extractor

> Exports telemetry data for specified project 

# Usage

```json
{
  "parameters": {},
  "image_parameters": {
    "db": {
      "host": "XXX",
      "port": 3306,
      "user": "XXX",
      "database": "XXX",
      "#password": "xxx"
    }
  }
}
```

## Development
 
Clone this repository and init the workspace with following command:

```
git clone https://github.com/keboola/ex-telemetry-data
cd ex-telemetry-data
docker-compose build
docker-compose run --rm dev composer install --no-scripts
```

Run the test suite using this command:

```
docker-compose run --rm dev composer tests
```

## Table and column descriptions

`src/TableDescriptions.php` is generated from
[`_data/telemetry_tables.yml`](https://github.com/keboola/connection-docs/blob/main/_data/telemetry_tables.yml)
in keboola/connection-docs, the source of the [Telemetry Data docs](https://help.keboola.com/components/extractors/other/telemetry-data/).
Don't edit it manually; regenerate it instead:

```
pip install pyyaml
scripts/generate-table-descriptions.py
```

Rerun it when the docs change and release a new version so customers get the new texts.
