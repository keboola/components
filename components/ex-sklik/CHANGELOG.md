# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added, configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Tests: the datadir tests replay recorded HTTP traffic offline through the recording proxy (keboola.vcr 0.8.0,
  keboola/php-vcr-tests 0.1), so pull requests need no Sklik token. The unit tests that call the API, live tests
  and re-recording run only when started by hand. No change to the component.
