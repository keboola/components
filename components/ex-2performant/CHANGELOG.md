# Changelog

## Unreleased

- The logger configuration in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- The image builds again on Debian 9 without apt (archive keys expired): every library is pinned to the version in
  the released image 0.1.5, and a test runs the component against a local fake API (CFTL-960).
- Older history: `change_log.md`.
