# Changelog

## Unreleased

- Copy only (PRDCT-586, ADR-0007): short and long description now kept in this folder, with a Features table, and a README Features, Prerequisites and Sync overview. No code, schema or behaviour change.

## 3.5.12

- Writes Storage table and column descriptions as BigQuery table and field descriptions after the load (per-table
  `propagateDescriptions`, on by default; existing descriptions are never cleared; a failed update is only a warning).
- Tests: offline VCR functional tests (30 recorded cases: the `list` sync action, full, incremental, partitioned and
  clustered loads, and their failures) replay without credentials. The live tests run only when started by hand.
- CI: test settings point at the shared CI test project 2703.
