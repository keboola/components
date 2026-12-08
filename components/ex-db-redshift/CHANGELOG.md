# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 9.0.6

- Table and column comments are written to Storage as table and column descriptions (per-row `propagateDescriptions`, on by default; CFTL-615). The code came into the monorepo with the import from the old repository's default branch but was never released there (live 9.0.5).
- The manifest no longer declares a "redshift" data type for the columns.
- Build: the image is no longer based on the archived Debian buster.
