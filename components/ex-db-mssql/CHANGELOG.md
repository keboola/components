# Changelog

## Unreleased

- A custom query with a result column that has no name (for example `SELECT COUNT(*) FROM t`) now fails as a user error that names the column and shows how to name it (`AS row_count`), on both the PDO and the BCP path. Before, the PDO path ended with an internal error and the BCP path with a dump of the metadata. (CFTL-896)
- CDC mode: when the change window cannot be read (the capture job has not run, the capture instance is missing or not readable, or the stored state is older than the CDC retention), the run now fails with an explicit message instead of SQL Server's misleading "insufficient number of arguments" error, and `cdcModeFullLoadFallback` recovers from it with a full load. After such a full load the previous `lastFetchedTime` is kept when no new watermark is available, so the next run continues with CDC instead of failing on a missing `KBC__DELETED` column. The LSN bounds are read in an order that cannot misfire while the capture job is writing. A watermark whose mapping rows CDC cleanup has already removed is reported as unavailable (or recovered by the fallback) instead of silently resuming at the first retained change. With incremental loading the fallback is refused with an explicit error, because a full load merged by primary key cannot remove rows deleted at the source in the meantime. (CFTL-684)
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 8.13.0

- Custom queries: new row option `queryNativeTypes` (default `false`). With it on, a custom query exported by the PDO adapter (BCP disabled, or after a BCP failure) reports real column types (INTEGER, NUMERIC, FLOAT, DATE, TIMESTAMP) instead of `STRING`, the same as the BCP path, including identity columns. Columns of alias types (`CREATE TYPE ... FROM`) stay `STRING` on the PDO path. A row that turns the option on must write to a new output table (CFTL-839).

## 8.12.0

- Catch-up: the folder now holds the code of the live tag 8.12.0 (PHP 8.5 on Debian bookworm with updated SQL Server drivers and dependencies). Version set to the live tag; nothing new is released.
