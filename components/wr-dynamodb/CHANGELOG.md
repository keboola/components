# Changelog

## Unreleased

- The logger configuration in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- The image builds again on Debian 9 without apt (archive keys expired): every library is pinned to the version in
  the released image 1.0.1, `regex` is compiled in a separate build stage, and a test runs the component against a
  local fake DynamoDB API (CFTL-960).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
