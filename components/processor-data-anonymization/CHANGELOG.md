# Changelog

## Unreleased

- Tests: the lint check runs again, and a new test covers a sliced table with `.7z` slices. The libraries are pinned
  to the versions of the released image 1.3.2, except py7zr 1.1.4: a crafted `.7z` slice can no longer write outside
  its folder.
- The folder now holds the code of keboola/kds-team.processor-data-anonymization (default branch, equal to the live
  1.3.2). The earlier snapshot came from the old Bitbucket repo at 1.2.1.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
