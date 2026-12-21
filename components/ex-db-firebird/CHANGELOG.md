# Changelog

## Unreleased

- Image builds again: apt reads the Debian archive; base image (`php:7.4-cli`) unchanged. Composer is pinned to 2.2.25, because the newest one changes how errors are reported.
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
