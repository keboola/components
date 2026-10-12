JSONL Processor
=============

Description

This processor can be used to convert jsonl files to csv files to further consume in Keboola.

[TOC]


Configuration
=============

This processor has the following configuration parameters:

- `debug` [bool] (optional) - DEFAULT: `false` Can be used to track progress in case you are processing a large number of files. It also has increased verbosity.
- `add_source_column` [bool] (optional) - DEFAULT: `false` Adds a new column to the output with the name of the source file. This can help with debugging or additional processing. 
- `fail_on_error` [bool] (optional) - DEFAULT: `false` If set to True, the processor will stop on any error. Otherwise, it will simply skip files that cannot be processed.
- `destination.table_name` [str] (optional) - Name of the resulting table. Defaults to "converted_jsonl". 
- `destination.incremental` [bool] (optional) - If set to true, the table will be stored incrementally. Default is full load.
- `destination.primary_key` [list] (optional) - Can be used to do incremental loads and deduplication. It is a JSON-path split by nesting separator character (`.` by default)
  of properties that can be used as primary key of each object. E.g. `customer.id` to get `id` from
  object `{"customer":{"id":123, "name":"David"}}`
- `destination.pk_nesting_separator` [list] (optional) DEFAULT: `.` - String to define object nesting in primary key
  JSON path. This is useful when the column name contains `.` character. E.g. use `|` and primary key `customer.data|id` to
  get `id` from object `{"customer.data":{"id":123, "name":"David"}}`

Configuration Example
======
Incremental load:
```
  "parameters": {
    "debug": true,
    "destination": {
      "table_name": "test",
      "incremental": true,
      "primary_key": ["id", "customer.id"]
      "pk_nesting_separator": "."
    },
    "add_source_column": true,
    "fail_on_error": true
  }
```
The configuration above will create a table named `test` with columns `record`, `source`, `id` and `customer__id` where `id` and `customer__id` are primary keys.

Full load:
```
  "parameters": {
    "destination": {
      "table_name": "demo"
    }
  }
```
This configuration will create a table named `demo` with a single column `record`.

Output
======

Jsonl files are processed into a csv file with defined name or as `converted_jsonl` as default.
Resulting jsons are stored in `record` column. Additional columns defined in `destination.primary_key` are stored as primary keys.

Development
-----------

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to
your custom path in the `docker-compose.yml` file:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clone this repository, init the workspace and run the component with following
command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
git clone https://bitbucket.org/kds_consulting_team/kds-team.processor-jsonl kds-team.processor-jsonl
cd kds-team.processor-jsonl
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and lint check using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Integration
===========

For information about deployment and integration with KBC, please refer to the
[deployment section of developers
documentation](https://developers.keboola.com/extend/component/deployment/)
