# Changelog

## Unreleased

- Tests: removed a committed copy of a test symlink to /dev/full; the test creates it at run time. Tools that read every file of a checkout no longer hang on it. No change to the component. (CFTL-951)
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 3.5.0

- CI: the tests start the MongoDB services before they run, with a default MongoDB version. No change to the component. (CFTL-876)
- New optional `incrementalFetchingLookback` for incremental fetching: re-reads a window before the stored state, so documents that become visible late are not skipped. A duration (e.g. `"5 minutes"`) for date columns, a number for numeric columns (integer, double, Decimal128); the saved state stays the real maximum. Not allowed together with `limit`. Use it with incremental load and a primary key; without a primary key the re-read documents are appended as duplicates. (CFTL-876)
- A read preference that no available node matches (`FailedToSatisfyReadPreference`) now fails with a user error that names the cause, instead of an internal error. (CFTL-876)
