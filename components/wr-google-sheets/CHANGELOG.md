# Changelog

## Unreleased

- Tests: the Google Drive and Sheets tests are wired to replay recorded traffic offline through the recording proxy,
  one cassette per test method. Test data that was random (`uniqid()` cell values and sheet titles) is now fixed, and
  the two large-table tests write fewer rows when recorded or replayed, so the cassettes match and stay small. The
  service-account test stays live-only. Cassettes are not recorded yet (the stored Google token is no longer valid).
  No change to the component.
