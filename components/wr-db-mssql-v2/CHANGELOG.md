# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 5.0.4

- Storage table and column descriptions are written to SQL Server as `MS_Description` extended properties (per-table `propagateDescriptions`, default on; a failure is only a warning).
