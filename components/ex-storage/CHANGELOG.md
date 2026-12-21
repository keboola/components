# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Tests: the Storage extractor tests replay recorded Storage API and S3 traffic offline through the recording
  proxy, one cassette per test method including the table clean-up in `setUp()`, so CI needs no Storage tokens. The
  export's `changedSince` (the current time in one test) is left out of request matching. Recorded against the test
  bucket `in.c-ex-storage` with new read and write tokens. No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
