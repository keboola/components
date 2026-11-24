Extracts tables, or the results of your own SQL queries, from a Microsoft SQL Server database (2012 to 2022) into Storage, one configuration row per table or query.

| Feature | Supported | Notes |
|---|---|---|
| Incremental fetch | Yes | By a column: from the last value (`watermark`, with an optional lookback) or a fixed range (`window`). Or CDC mode. |
| Incremental load | Yes | Optional. Rows are merged by primary key; without it the output table is replaced on every run. |
| Deleted records | Partly | CDC mode marks them in a `KBC__DELETED` column. Otherwise a deleted row leaves Storage only when a full export replaces the table. |
| Custom data | Yes | Custom SQL queries instead of a table. |
| Authentication | — | Database user and password; optional SSL with a CA certificate. |
| Network | — | SSH tunnel available. The database must be reachable from Keboola, directly or through the tunnel. |
| Typed tables | Yes | Custom queries exported without BCP report real types only with `queryNativeTypes`. |
| Development branches | Yes | The component only reads from the database. |

Each run exports the whole table unless you set an incremental fetching column or turn on CDC mode. In CDC mode the first run exports the whole table and every later run reads only the net changes since the last run, with a `KBC__DELETED` column for deleted rows. With incremental loading on, rows are merged into the output table by primary key.

What you need before you start is in the component's README.
