# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- The test script `scripts/build_n_test.sh` runs the pytest tests, as the old CI did; with unittest it found 0
  tests (CFTL-997). No change to the component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
