# Changelog

## Unreleased

- CI runs the tests of both apps again (it ran none).
- Released from this repo again: `keboola.ex-iceberg` and `keboola.wr-iceberg` are no longer held, and each keeps its own version, equal to its live tag 0.0.2. The folder is ahead of the live code only in dependencies: keboola-component 1.6.10 -> 1.11.0, freezegun 1.5.2 -> 1.5.5, test-only VCR dependencies; the code in `src/` is the same. The next release of either app ships these. This change releases nothing. (CFTL-1063)
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
