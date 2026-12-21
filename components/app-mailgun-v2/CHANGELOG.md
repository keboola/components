# Changelog

## Unreleased

- The logger configuration in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- Image builds again: apt reads the Debian archive; base image (`python:3.8.9-slim`) and Python 3.8.9 version unchanged. (CFTL-953)
