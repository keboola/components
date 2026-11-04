# Changelog

## Unreleased

- Tests: the functional tests replay recorded S3 traffic offline through the recording proxy (keboola.vcr), so pull
  requests need no AWS credentials. Live tests and re-recording run only when started by hand. No change to the
  component.
