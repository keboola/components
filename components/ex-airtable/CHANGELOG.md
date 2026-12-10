# Changelog

## Unreleased

## 1.2.4

- Releases the native data types code (1.2.1-1.2.3 never ran in production; this replaces 1.2.0). Native data types stay off until the Developer Portal setting `dataTypeSupport` is switched; until then the tables are the same as with 1.2.0. Fixed against the held code: child tables are written again, the manifest matches the CSV columns, percent/currency/number are FLOAT, and incremental runs keep columns from state.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Tests: recorded-HTTP (VCR) functional tests against a synthetic Airtable base: test cases, sanitizers for the token and the expiring attachment URLs, and the test runner. Normal runs are unchanged; a platform debug run (which records its HTTP calls) shows attachment and thumbnail URLs as `REDACTED` in its output. The Dockerfile has a `test` stage for recording inside the image; the default (production) image is unchanged.
- CI: the Storage token of the test configuration has its source in 1Password. No change to the component.
- Library update: keboola-component 1.6.13 -> 1.12.0 (needed by the test recorder). Output tables, manifests and state are byte-identical in an offline comparison with typed and legacy manifests.
