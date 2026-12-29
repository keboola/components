# Changelog

## Unreleased

## 1.2.8

- Fixed: jobs with the message body from a template file could fail with an internal error (`'>' not supported between instances of 'datetime.datetime' and 'NoneType'`).
- Copy only: configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
