# Snowflake DB Writer
[![GitHub Actions](https://github.com/keboola/db-writer-snowflake/actions/workflows/push.yml/badge.svg)](https://github.com/keboola/db-writer-snowflake/actions/workflows/push.yml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/keboola/db-writer-snowflake/blob/master/LICENSE.md)

This component writes data to a Snowflake database.

### Column length / precision

The `size` column property is rendered into DDL for the following types:

- `NUMBER`, `DECIMAL`, `NUMERIC` — `(precision, scale)`, e.g. `"size": "38,0"`
- `CHAR`, `CHARACTER`, `VARCHAR`, `STRING`, `TEXT`, `BINARY` — `(length)`, e.g. `"size": "255"`
- `TIME`, `DATETIME`, `TIMESTAMP`, `TIMESTAMP_NTZ`, `TIMESTAMP_LTZ`, `TIMESTAMP_TZ` — `(precision)`, an integer 0–9, e.g. `"size": "9"`

For all other types `size` is ignored. Invalid precision values are surfaced by Snowflake at DDL execution time.

## Example Configuration

```json
    {
      "db": {        
        "host": "HOST",
        "port": "PORT",
        "database": "DATABASE",
        "user": "USERNAME",
        "password": "PASSWORD",
        "schema": "SCHEMA",
        "warehouse": "WAREHOUSE",
        "ssh": {
          "enabled": true,
          "keys": {
            "private": "ENCRYPTED_PRIVATE_SSH_KEY",
            "public": "PUBLIC_SSH_KEY"
          },
          "sshHost": "PROXY_HOSTNAME"
        }
      },
      "tables": [
        {
          "tableId": "simple",
          "dbName": "simple",
          "export": true, 
          "incremental": true,
          "primaryKey": ["id"],
          "items": [
            {
              "name": "id",
              "dbName": "id",
              "type": "int",
              "size": null,
              "nullable": null,
              "default": null
            },
            {
              "name": "name",
              "dbName": "name",
              "type": "nvarchar",
              "size": 255,
              "nullable": null,
              "default": null
            },
            {
              "name": "glasses",
              "dbName": "glasses",
              "type": "nvarchar",
              "size": 255,
              "nullable": null,
              "default": null
            }
          ]                                
        }
      ]
    }
```

## Snowflake-managed Iceberg tables

A table (or configuration row) can write to a Snowflake-managed Iceberg table instead of a native table. The option
is off by default; set it in the configuration JSON:

```json
{
  "tableType": "iceberg",
  "icebergExternalVolume": "MY_VOLUME",
  "icebergBaseLocation": "my/path",
  "icebergPartitionBy": ["DAY(\"order_date\")"]
}
```

- `tableType`: `native` (default) or `iceberg`.
- `icebergExternalVolume`, `icebergBaseLocation`, `icebergPartitionBy`: optional. They are used only when the writer
  creates the table. Without an external volume, Snowflake uses the default of the schema, database or account.
  The partition expressions go into `PARTITION BY` as they are written: put column names in double quotes, because
  they are case-sensitive.

With `iceberg`:

- A missing table is created with `CREATE ICEBERG TABLE ... CATALOG = 'SNOWFLAKE'`. String columns become `VARCHAR`
  of the maximum length, and time and timestamp columns without a size get precision 6.
- The writer loads the rows through a temporary table with these same types. A time or timestamp column without a
  size keeps microseconds. To keep nanoseconds in an existing Iceberg v3 column with precision 9, set `"size": "9"`.
- A full load does not swap tables (Snowflake cannot swap Iceberg tables). It replaces all rows with
  `INSERT OVERWRITE`, so the table, its structure, partitioning and grants stay. The role needs `INSERT` and `DELETE`
  on the table. Columns that the configuration adds must exist in the table: add them with
  `ALTER ICEBERG TABLE ... ADD COLUMN`.
- A full load into an existing Iceberg table does not change its primary key.
- An existing native table with the same name stops the job with an error.

On an incremental load with any table type, a missing primary key on an existing Iceberg table is added with
`ALTER ICEBERG TABLE`.

## Development

Required Snowflake resources for the writer:

```sql
CREATE DATABASE "snowflake_writer";
USE DATABASE "snowflake_writer";
CREATE TRANSIENT SCHEMA "snowflake_writer";
CREATE WAREHOUSE "snowflake_writer" WITH 
  WAREHOUSE_SIZE = 'XSMALL' 
  WAREHOUSE_TYPE = 'STANDARD' 
  AUTO_SUSPEND = 900 
  AUTO_RESUME = TRUE;
CREATE ROLE "snowflake_writer";
GRANT USAGE ON WAREHOUSE "snowflake_writer" TO ROLE "snowflake_writer";
GRANT USAGE ON DATABASE "snowflake_writer" TO ROLE "snowflake_writer";
GRANT ALL ON SCHEMA "snowflake_writer" TO ROLE "snowflake_writer";
GRANT CREATE ICEBERG TABLE ON SCHEMA "snowflake_writer" TO ROLE "snowflake_writer";
GRANT ALL ON FUTURE TABLES IN SCHEMA "snowflake_writer" TO ROLE "snowflake_writer";
GRANT ALL ON FUTURE VIEWS IN SCHEMA "snowflake_writer" TO ROLE "snowflake_writer";
CREATE USER "snowflake_writer" 
  PASSWORD = 'password' 
  DEFAULT_ROLE = "snowflake_writer" 
  DEFAULT_WAREHOUSE = "snowflake_writer" 
  DEFAULT_NAMESPACE = "snowflake_writer"."snowflake_writer" 
  MUST_CHANGE_PASSWORD = FALSE;
GRANT ROLE "snowflake_writer" TO USER "snowflake_writer";
```

The application is developed locally using Test-Driven Development (TDD).

### Setup Instructions

1. Clone the repository: `git clone git@github.com:keboola/db-writer-snowflake.git`
2. Change to the project directory: `cd db-writer-snowflake`
3. Install dependencies: `docker-compose run --rm php composer install -n`
4. Create a `.env` file:
```bash
STORAGE_API_TOKEN=
KBC_URL=
KBC_RUNID=
DB_HOST=
DB_PORT=
DB_DATABASE=
DB_USER=
DB_PASSWORD=
DB_SCHEMA=
DB_WAREHOUSE=
```
5. Run docker-compose, which will trigger PHPUnit: `docker-compose run --rm app`

## License

MIT licensed, see the [LICENSE](./LICENSE) file.
