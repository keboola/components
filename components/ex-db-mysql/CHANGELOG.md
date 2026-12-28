# Changelog

## Unreleased

- Fix: a table export without a column list (`columns: []`) no longer lists INVISIBLE columns (MySQL 8.0.23+) in its manifest, because `SELECT *` does not return them; before, Storage rejected the load with a column count mismatch. An invisible column named in `columns` is still exported, and the table list (`getTables`) still shows invisible columns.
- Tests: the MySQL containers report healthy only once they accept TCP connections, so the tests no longer start during the image's first-boot initialisation.
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Docs: the README describes the `initQueries` option and how to set the session timezone with it. No change to the component.
- Catch-up: the folder now holds the code of the live tag 7.8.0 (custom query manifests can carry MySQL native types, opt-in per row). Version set to the live tag; nothing new is released.
