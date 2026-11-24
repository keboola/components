# Changelog

## Unreleased

- Copy only (PRDCT-586, ADR-0007): short and long description now kept in this folder (the short one unchanged from the Developer Portal), with a Features table, and a README Features, Prerequisites and Sync overview. No code, schema or behaviour change.
- CDC mode: when the change window cannot be read (the capture job has not run, the capture instance is missing or not readable, or the stored state is older than the CDC retention), the run now fails with an explicit message instead of SQL Server's misleading "insufficient number of arguments" error, and `cdcModeFullLoadFallback` recovers from it with a full load. After such a full load the previous `lastFetchedTime` is kept when no new watermark is available, so the next run continues with CDC instead of failing on a missing `KBC__DELETED` column. The LSN bounds are read in an order that cannot misfire while the capture job is writing. A watermark whose mapping rows CDC cleanup has already removed is reported as unavailable (or recovered by the fallback) instead of silently resuming at the first retained change. With incremental loading the fallback is refused with an explicit error, because a full load merged by primary key cannot remove rows deleted at the source in the meantime. (CFTL-684)

## 8.13.0

- Custom queries: new row option `queryNativeTypes` (default `false`). With it on, a custom query exported by the PDO adapter (BCP disabled, or after a BCP failure) reports real column types (INTEGER, NUMERIC, FLOAT, DATE, TIMESTAMP) instead of `STRING`, the same as the BCP path, including identity columns. Columns of alias types (`CREATE TYPE ... FROM`) stay `STRING` on the PDO path. A row that turns the option on must write to a new output table (CFTL-839).

## 8.12.0

- Catch-up: the folder now holds the code of the live tag 8.12.0 (PHP 8.5 on Debian bookworm with updated SQL Server drivers and dependencies). Version set to the live tag; nothing new is released.
