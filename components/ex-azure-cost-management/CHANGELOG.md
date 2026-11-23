# Changelog

## Unreleased

- Docs: the README no longer lists the deprecated `TheLastMonth` time frame and points to `TheLastBillingMonth`. The configuration still accepts the value, so no existing configuration changes.
- Release metadata: `keboola.ex-azure-cost-management-sp` now moves with `keboola.ex-azure-cost-management`. It runs the same image, and the old repository set the same tag on it; a release now does the same (`imageFrom`). No change to the component.
- Tests: the datadir tests replay recorded HTTP traffic offline through the recording proxy (keboola.vcr 0.8.0,
  keboola/php-vcr-tests 0.1), so pull requests need no Azure credentials. The in-process OAuth and client tests and
  re-recording run only when started by hand. No change to the component.
