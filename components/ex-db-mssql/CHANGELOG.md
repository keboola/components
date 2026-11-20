# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 8.13.0

- Custom queries: new row option `queryNativeTypes` (default `false`). With it on, a custom query exported by the PDO adapter (BCP disabled, or after a BCP failure) reports real column types (INTEGER, NUMERIC, FLOAT, DATE, TIMESTAMP) instead of `STRING`, the same as the BCP path, including identity columns. Columns of alias types (`CREATE TYPE ... FROM`) stay `STRING` on the PDO path. A row that turns the option on must write to a new output table (CFTL-839).

## 8.12.0

- Catch-up: the folder now holds the code of the live tag 8.12.0 (PHP 8.5 on Debian bookworm with updated SQL Server drivers and dependencies). Version set to the live tag; nothing new is released.
