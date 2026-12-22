# Changelog

## Unreleased

- The short description in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Image builds again: apt reads the Debian archive. Every library has the version of the released image 0.1.3.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Short description: says the extractor reads item changes from DynamoDB tables with Streams enabled, since a table without an enabled stream has nothing to read. Text only; the next release replaces the portal text. No code or behaviour change.
