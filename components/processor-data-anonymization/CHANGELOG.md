# Changelog

## Unreleased

- Tests: the lint check runs again. The libraries are pinned to the versions of the released image 1.3.2, except two
  with fixes: a .7z input can no longer write outside its folder, and a table without its key columns no longer fails.
- The folder now holds the code of keboola/kds-team.processor-data-anonymization (default branch, equal to the live
  1.3.2). The earlier snapshot came from the old Bitbucket repo at 1.2.1.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
