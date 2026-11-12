# Changelog

## Unreleased

## 0.0.8

- Fix: the sync mode "incremental" that the configuration form offers now loads the output tables incrementally.
  Before, a row with that value failed with a validation error. The value "incremental_sync" stays accepted.
- Import: the folder now holds the code of tag 0.0.7, the version the platform runs. The first import took the old
  repository's default branch, which held only a README. No change to the component.
