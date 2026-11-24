# Changelog

## Unreleased

- Image builds again: apt reads the Debian archive; base image (`python:3.8.6-slim`) and Python 3.8.6 version unchanged. (CFTL-953)
- Release metadata: `kds-team.wr-firebolt-s3` now moves with `kds-team.wr-firebolt`. It runs the same image, and the old repository set the same tag on it; a release now does the same (`imageFrom`). No change to the component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.

