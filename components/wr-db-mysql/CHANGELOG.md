# Changelog

## Unreleased

## 2.1.0

- Storage table and column descriptions are written as MySQL table and column comments (per-table `propagateDescriptions`, on by default; a failure is only a warning).
- Column comments leave column definitions unchanged: MariaDB columns with a CHECK constraint (including JSON) and binary columns with a default value are skipped with a warning, and columns on the table's default collation do not get an explicit charset.
