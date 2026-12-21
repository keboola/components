# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 2.1.0

- Storage table and column descriptions are written as MySQL table and column comments (per-table `propagateDescriptions`, on by default; a failure is only a warning).
- Column comments leave column definitions unchanged: MariaDB columns with a CHECK constraint (including JSON) and binary columns with a default value are skipped with a warning, and columns on the table's default collation do not get an explicit charset.
