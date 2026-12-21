# Changelog

## Unreleased

## 0.0.20

- Fix: an invalid `changed_since` value now fails the job with a clear user error listing the valid formats instead of crashing with an unhandled exception. Ported from keboola/component-data-gateway#18.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
