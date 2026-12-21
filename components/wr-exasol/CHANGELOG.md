# Changelog

## Unreleased

- The configuration and row schema in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Tests: the functional tests run in CI again, against a local Exasol database. The image has the same library versions as the released image 1.0.0.
- Image builds again: apt reads the Debian archive; base image (`python:3.8.6-slim`) and Python 3.8.6 version unchanged. (CFTL-953)
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Copy only: shortDescription updated from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
