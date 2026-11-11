# Changelog

## Unreleased

- CI: the tests start the MongoDB services before they run, with a default MongoDB version. No change to the component. (CFTL-876)
- New optional `incrementalFetchingOverlap` (seconds) for incremental fetching on date columns: re-reads a window before the stored state, so documents that become visible late are not skipped. Not allowed together with `limit`. (CFTL-876)
