[![Code Climate](https://codeclimate.com/github/keboola/google-bigquery-writer/badges/gpa.svg)](https://codeclimate.com/github/keboola/google-bigquery-writer)
[![Test Coverage](https://codeclimate.com/github/keboola/google-bigquery-writer/badges/coverage.svg)](https://codeclimate.com/github/keboola/google-bigquery-writer/coverage)

# Google BigQuery writer

Writes tables from Storage to a Google BigQuery dataset, with partitioning and clustering.

## Features

| Feature | Supported | Notes |
|---|---|---|
| Incremental fetch | — | Destination. |
| Incremental load | Yes | Optional, per table. Incremental appends the rows to the BigQuery table (no update by primary key); otherwise the table is dropped and created again on every run. |
| Deleted records | No | Rows deleted in Storage stay in an incrementally written BigQuery table. |
| Custom data | Yes | Column names and BigQuery types per column; time or range partitioning and clustering per table. |
| Authentication | — | Google service account JSON key. |
| Network | — | No setup needed. |
| Typed tables | Partly | BigQuery column types come from the configuration, not from Storage data types. |
| Development branches | Partly | A run in a branch writes to the real BigQuery dataset. |

## Prerequisites

- **Account and plan:** A Google Cloud project with BigQuery enabled.
- **Access:** A service account of that project and its JSON key.
- **Permissions:** The service account needs the `BigQuery User` and `BigQuery Job User` roles.
- **Network:** No network setup needed.
- **Set up first:** In Google Cloud, IAM > Service accounts: create the service account, add the two roles and
  create a JSON key. Paste the key into the configuration.

## Sync overview

- **Dataset:** created on the first run when it does not exist, in the configured `location`.
- **Full write (default):** every run drops the BigQuery table and creates it again from the Storage table.
- **Incremental write:** rows are appended to the existing table. The column definition must still match the
  BigQuery table. Nothing is updated or deduplicated by primary key, and rows deleted in Storage stay in BigQuery.
- **Partitioning and clustering:** set per table (`partitioning`, `clustering_columns`); they apply when the table
  is created.

## Set up

```
docker-compose build
```

## Development

### Offline tests (no credentials)

`tests/functional/` holds recorded BigQuery traffic (VCR cassettes). The offline suite lints the code and replays
these recordings, with no credentials and no BigQuery calls:

```
docker compose run --rm test
```

The cases are defined in `tests/setup/configs.json` (cases that call BigQuery),
`tests/setup/configs_offline.json` (cases that fail before any call) and `tests/setup/configs_rejected_key.json`
(Google rejects the service account; recorded with a throwaway key). To record again, delete the case folders in
`tests/functional/` and run `tests/setup/record.sh <secrets.json>` in the component image, with
`{"parameters": {"service_account": {"#private_key": "...", "client_email": "..."}}}` in `secrets.json`. The
recorded cases use the dataset `wr_google_bigquery_v2_vcr`: drop it before you record. Check the recordings with
`tools/component cassettes wr-google-bigquery-v2` before you commit them.

### Live tests

The live tests in `test/` call BigQuery. Create `.env` file, that contains required env variables
```
OAUTH_CLIENT_ID=
OAUTH_CLIENT_SECRET=

OAUTH_ACCESS_TOKEN=
OAUTH_REFRESH_TOKEN=

SERVICE_ACCOUNT_USER=
SERVICE_ACCOUNT_MANAGE=

BIGQUERY_PROJECT=my_project
BIGQUERY_DATASET=my_dataset
BIGQUERY_TABLE=my_table
```

PyTest tests are located in `/test`, to start the testsuite, run 

```
docker-compose run --rm tests 
```

To run a specific test, run

```
docker-compose run --rm tests py.test -k my_test
```

## Actions

### list

`list` action returns a list of projects and datasets in this format

```json
{
    "projects": [
        {
            "id": "bigquery-writer-158018",
            "name": "BigQuery Writer",
            "datasets": [
                {
                    "id": "travis_test",
                    "name": "travis_test"
                }
            ]
        }
    ]
}
```

## Development Credentials

### OAuth

- Create OAuth client IDs or obtain an existing client id (`OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET`)
- Use these client credentials in (https://developers.google.com/oauthplayground)[Google OAuth playground] to create new authorization, use `https://www.googleapis.com/auth/bigquery` scope 

### Service Account

This app requires 2 sets of service account credentials - one for managing the tests (fixtures, etc), one for running the tests. They have different scopes.

#### Manage

- Create a new service account (IAM > Service accounts), e.g. `BigQuery Writer Manage`
- Add `BigQuery Data Owner` and `BigQuery Job User` roles to the user
- Create JSON key
- Remove newlines from the JSON and assign it to the `SERVICE_ACCOUNT_MANAGE` variable in the `.env` file  

#### User

- Create a new service account (IAM > Service accounts), e.g. `BigQuery Writer User`
- Add `BigQuery User` and `BigQuery Job User` roles to the user
- Create JSON key
- Remove newlines from the JSON and assign it to the `SERVICE_ACCOUNT_USER` variable in the `.env` file

## Configuration Example

```json
{
  "storage": {
    "input": {
      "tables": [
        {
          "source": "in.c-bucket.table1",
          "destination": "in.c-bucket.table1.csv",
          "columns": [
            "string",
            "integer",
            "float",
            "boolean",
            "timestamp"
          ]
        }
      ]
    }
  },
  "action": "run",
  "parameters": {
    "dataset": "bigquery_writer_test",
    "service_account": {
      "#private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
      "client_email": "keboola-connection-bigquery-wr@my_bigquery_project.iam.gserviceaccount.com",
      "token_uri": "https://oauth2.googleapis.com/token",
      "project_id": "my_bigquery_project"
    },    
    "tables": [
      {
        "dbName": "table1",
        "chunkSize": 10000, 
        "tableId": "in.c-bucket.table1", 
        "partitioning": "time",
        "partitioning_granularity": "DAY",
        "partitioning_column": "timestamp",
        "partition_expiration_ms": 7776000000,
        "require_partition_filter": true,
        "clustering": true,
        "clustering_columns": ["category", "category2"],
        "propagateDescriptions": true,
        "items": [
          {
            "name": "string",
            "dbName": "string",
            "type": "STRING"
          },
          {
            "name": "integer",
            "dbName": "integer",
            "type": "INTEGER"
          },
          {
            "name": "float",
            "dbName": "float",
            "type": "FLOAT"
          },
          {
            "name": "boolean",
            "dbName": "boolean",
            "type": "BOOLEAN"
          },
          {
            "name": "timestamp",
            "dbName": "timestamp",
            "type": "TIMESTAMP"
          },
          {
            "name": "category",
            "dbName": "category",
            "type": "INTEGER"
          },
          {
            "name": "category2",
            "dbName": "category2",
            "type": "STRING"
          }
        ]
      }
    ]
  }
}
```

`propagateDescriptions` (default `true`) writes the Storage table description and column descriptions from the input table manifest as the BigQuery table and field descriptions after the load. Existing descriptions are never cleared; a failed update is logged as a warning.

## License

MIT licensed, see [LICENSE](./LICENSE) file.
