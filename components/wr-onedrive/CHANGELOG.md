# Changelog

## Unreleased

- Fix: when the workbook session expired, Microsoft could discard rows that it had accepted in that session, and the
  job still succeeded with missing rows. The writer now continues without a session after the first expiry and writes
  the batches of the lost session again from the source file. If the source rows cannot be read again, the job fails
  with a user error. Ported from keboola/wr-onedrive v1.6.6 (keboola/wr-onedrive#39). No change to the configuration
  or the output.
- Tests: the unit and datadir tests replay recorded HTTP traffic offline through the recording proxy (keboola.vcr
  0.9.2, keboola/php-vcr-tests 0.2), so pull requests need no Microsoft credentials. Temporary test files get names
  derived from the test case when recording and replaying. The `tests/api` suite and re-recording run only when
  started by hand. No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
