# Changelog

## Unreleased

## 3.5.12

- Writes Storage table and column descriptions as BigQuery table and field descriptions after the load (per-table
  `propagateDescriptions`, on by default; existing descriptions are never cleared; a failed update is only a warning).
- Tests: offline VCR functional tests (30 recorded cases: the `list` sync action, full, incremental, partitioned and
  clustered loads, and their failures) replay without credentials. The live tests run only when started by hand.
- CI: test settings point at the shared CI test project 2703.
