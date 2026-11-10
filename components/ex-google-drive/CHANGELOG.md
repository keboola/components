# Changelog

## Unreleased

- Catch-up: version set to 2.7.7, the live tag of `keboola.ex-google-drive`. The folder already holds that code. The old value 3.1.0 was the tag of `keboola.ex-google-drive-v2`, which this folder does not release. Nothing new is released.
- Release metadata: a release no longer publishes this folder's image as `keboola.ex-google-drive-v2`; that app's
  live image comes from another repository. `keboola.ex-google-drive` is unchanged.
- Tests: the tests replay recorded Google Drive and Sheets traffic offline through the recording proxy, so pull
  requests need no OAuth credentials. The service-account test stays live-only. Live tests and re-recording run
  only when started by hand. No change to the component.
