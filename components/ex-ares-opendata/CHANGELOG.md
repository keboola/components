# Changelog

## Unreleased

- The logger configuration in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Import: the code now matches tag 1.0.1, the version the platform runs (date format hotfix, fixed progress log,
  local data folder default). The first import took the old repository's default branch, which lacks this tag. The
  folder's CI and Developer Portal files stay from that branch. No change to the running component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
