# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Fix (CFTL-875): when Microsoft ends the workbook session during a write, the writer now continues without a session
  and writes the affected rows again, so no rows are lost. Catch-up: the code of the live tag v1.6.6, released from
  the old repository (pull request 39) on 2026-11-10. Version set to the live tag; nothing new is released.
- Tests: the unit and datadir tests replay recorded HTTP traffic offline through the recording proxy (keboola.vcr
  0.9.2, keboola/php-vcr-tests 0.2), so pull requests need no Microsoft credentials. Temporary test files get names
  derived from the test case when recording and replaying. The `tests/api` suite and re-recording run only when
  started by hand. No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
