# Changelog

## Unreleased

- A malformed entry in `datasources` or `workbooks` (not an object, no `name`, no `type`) now fails the job as a user error that names the list and the entry position, instead of an internal error.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Copy only: configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
