# Changelog

## Unreleased

- The test script `scripts/build_n_test.sh` lints with ruff, as the old CI did; it called flake8, which the image
  does not have (CFTL-999). No change to the component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
