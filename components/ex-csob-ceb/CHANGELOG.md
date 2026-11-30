# Changelog

## Unreleased

- The image builds again on Debian 9 without apt (archive keys expired): every library is pinned to the version in
  the released image 0.2.0, and a test runs the component against a local fake CEB service over HTTPS (CFTL-960).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
