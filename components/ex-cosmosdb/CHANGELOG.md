# Changelog

## Unreleased

## 1.4.3

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
- Tests: the functional tests replay recorded Cosmos DB traffic offline through the recording proxy (keboola.vcr), so
  pull requests need no account key. Live tests and re-recording run only when started by hand.
- The NodeJs part connects through `HTTPS_PROXY` when the container sets both `HTTPS_PROXY` and
  `NODE_EXTRA_CA_CERTS` (the test recording proxy does). Without both, it connects directly, as before.
