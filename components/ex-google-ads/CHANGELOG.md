# Changelog

## Unreleased

- Tests: the unit and datadir tests are wired to replay recorded Google Ads API traffic offline through the
  recording proxy, one cassette per datadir case and per account-hierarchy test. The default date range (yesterday)
  in the search queries is masked for request matching. Cassettes are not recorded yet (the Google Ads test accounts
  are disabled). No change to the component.
