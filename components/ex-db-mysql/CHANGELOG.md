# Changelog

## Unreleased

- Fix: INVISIBLE columns (MySQL 8.0.23+) are no longer listed in the table metadata, because `SELECT *` does not return them. A table export with all columns (`columns: []`) now gets a manifest that matches the CSV instead of failing with a column count mismatch. An invisible column named explicitly in `columns` is still exported.
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Docs: the README describes the `initQueries` option and how to set the session timezone with it. No change to the component.
- Catch-up: the folder now holds the code of the live tag 7.8.0 (custom query manifests can carry MySQL native types, opt-in per row). Version set to the live tag; nothing new is released.
