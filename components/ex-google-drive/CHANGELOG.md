# Changelog

## Unreleased

- Tests: the tests replay recorded Google Drive and Sheets traffic offline through the recording proxy, so pull
  requests need no OAuth credentials. The service-account test stays live-only. Live tests and re-recording run
  only when started by hand. No change to the component.
