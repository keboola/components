# Changelog

## Unreleased

- Released from this repo again: the next release ships the 0.1.4 code, never released before (a `destination_id` without `stage.bucket` now ends as a user error with a clear message instead of an internal error). Tested in the platform against 0.1.3: same tables, columns, types, primary keys and descriptions. (CFTL-1041)
- Build: `cryptography` is pinned below 47. Version 47 warns on Python 3.8 at import, and the warning showed up in every job as an error event and at the top of user error messages. (CFTL-1041)
- Image builds again: apt reads the Debian archive; base image (`python:3.8.6-slim`) and Python 3.8.6 version unchanged. (CFTL-953)
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
