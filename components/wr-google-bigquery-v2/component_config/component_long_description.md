Writes tables from Keboola Storage to a [Google BigQuery](https://cloud.google.com/bigquery/) dataset, one configuration row per table. The dataset is created when it does not exist, in the location you choose.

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

You map each Storage column to a BigQuery column name and type. Without incremental loading every run drops the BigQuery table and creates it again; with it the rows are appended, so loading the same rows twice duplicates them.

What you need before you start is in the component's README.
