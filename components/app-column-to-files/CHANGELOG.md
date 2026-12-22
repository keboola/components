# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- A new image starts again: it lacked the library `pytz`, so every job would have failed after a release. The libraries have the versions of the released image 0.0.5. CI runs lint and the tests, one of which starts the component.
- Copy only: shortDescription added, longDescription added, configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
