# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Tests: the functional tests replay recorded S3 traffic offline through the recording proxy (keboola.vcr), so pull
  requests need no AWS credentials. Live tests and re-recording run only when started by hand. No change to the
  component.
