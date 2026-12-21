# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- Image builds again: the old base image is gone, so it builds on `python:3.7.3`, with the library versions of the released image 0.1.2. New test: the component starts.
- Copy only: shortDescription updated from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
