# Changelog

## Unreleased

- An expired or revoked QuickBooks sign-in (`invalid_grant`) now fails the job as a user error that asks to authorize the account again, not as an internal error.
- New option "Replace report tables" (`destination.replace_report_tables`, default off) overwrites the report tables on every run instead of keeping one row per period. The Load Type description now states what actually happens: data endpoint tables are always overwritten, report tables are kept per period. Default behavior unchanged (SUPPORT-18271).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
