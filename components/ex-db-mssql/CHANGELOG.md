# Changelog

## Unreleased

- CDC mode: when the change window cannot be read (the capture job has not run, the capture instance is missing or not readable, or the stored state is older than the CDC retention), the run now fails with an explicit message instead of SQL Server's misleading "insufficient number of arguments" error, and `cdcModeFullLoadFallback` recovers from it with a full load. After such a full load the previous `lastFetchedTime` is kept when no new watermark is available, so the next run continues with CDC instead of failing on a missing `KBC__DELETED` column. The LSN bounds are read in an order that cannot misfire while the capture job is writing. (CFTL-684)
- Catch-up: the folder now holds the code of the live tag 8.12.0 (PHP 8.5 on Debian bookworm with updated SQL Server drivers and dependencies). Version set to the live tag; nothing new is released.
