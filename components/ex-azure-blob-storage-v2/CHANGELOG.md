# Changelog

## Unreleased

- CI: the platform test now runs the test configuration in a team-owned test project against a dedicated test
  storage account; its Storage token comes from 1Password (`ci.secret_sources`). No change to the component
  (CFTL-960).
- The image builds again on Debian 9 without apt and git (archive keys expired): every library is pinned to the
  version in the released image 1.4.0; `kbcstorage` is built from the same fork commit `0f16fa3` as a commit archive
  with the released version `0.4.2.dev11+g0f16fa3`. A test runs the component against a local fake Blob Storage
  (CFTL-960).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
