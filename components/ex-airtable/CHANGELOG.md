# Changelog

## Unreleased

- Fixed the unreleased native data types code (not yet released; production stays on 1.2.0): child tables are written again, the manifest matches the CSV columns, percent/currency/number are FLOAT, and incremental runs keep columns from state.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Tests: prepared recorded-HTTP (VCR) functional tests: test cases, sanitizers for the token and the expiring attachment URLs, and the test runner. No change to the component's behaviour.
- Library update: keboola-component 1.6.13 -> 1.12.0 (needed by the test recorder). Output tables, manifests and state are byte-identical in an offline comparison with typed and legacy manifests.
