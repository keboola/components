# Changelog

## Unreleased

- A new image starts again: it lacked the library `pytz`, so every job would have failed after a release. The libraries have the versions of the released image 1.0.10. CI runs lint and the tests, one of which starts the component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
