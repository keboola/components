# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- Image builds again: apt reads the Debian archive; base image (`python:3.8.5-slim`) and Python 3.8.5 version unchanged. (CFTL-953)
- Copy only: shortDescription updated from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
