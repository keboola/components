# Changelog

## Unreleased

## 7.3.6

- Table and column comments (`COMMENT ON TABLE/COLUMN`) are written to Storage as table and column descriptions (per-row `propagateDescriptions`, on by default; CFTL-604). The code came into the monorepo with the import from the old repository's default branch but was never released there (live 7.3.5). Library: db-extractor-common ^17.4.
