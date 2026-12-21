# Changelog

## Unreleased

- A new image starts again: it lacked the library `requests`, so every job would have failed after a release. The libraries have the versions of the released image 0.1.3. CI runs lint and the tests, one of which starts the component.
