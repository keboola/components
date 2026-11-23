# Changelog

## Unreleased

- Fix: a failed request inside a batch (e.g. access denied or not found when listing worksheets or drives) now fails the job with its error message instead of silently returning no data (ported from the archived ex-onedrive#40).
- Catch-up: version set to 1.5.0, the live tag `v1.5.0`. The folder already holds that code (#112). Nothing new is released.
- Tests: the datadir tests replay recorded HTTP traffic offline through the recording proxy, so pull requests need
  no OAuth credentials. Live tests and re-recording run only when started by hand. No change to the component.
- Tests: the recording proxy and its PHP hook use released versions (keboola.vcr 0.8.0, keboola/php-vcr-tests 0.1).
