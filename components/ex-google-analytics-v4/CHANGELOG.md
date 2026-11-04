# Changelog

## Unreleased

- Tests: the datadir cases and the in-process Google tests are wired to replay recorded traffic offline through the
  recording proxy (one cassette per datadir case and per test method). Request dates that the tests compute from
  today are left out of request matching. The Storage configuration migration test stays live-only. Cassettes are
  not recorded yet (the stored Google token is no longer valid). No change to the component.
