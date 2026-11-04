# Changelog

## Unreleased

- Tests: the datadir tests replay recorded HTTP traffic offline through the recording proxy, so pull requests need
  no OAuth credentials. Live tests and re-recording run only when started by hand. No change to the component.
- Tests: the recording proxy and its PHP hook use released versions (keboola.vcr 0.8.0, keboola/php-vcr-tests 0.1).
