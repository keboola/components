# Changelog

## Unreleased

- Tests: the Storage extractor tests are wired to replay recorded Storage API and S3 traffic offline through the
  recording proxy, one cassette per test method including the table clean-up in `setUp()`. The export's
  `changedSince` (the current time in one test) is left out of request matching. Cassettes are not recorded yet
  (the stored test tokens are no longer valid). No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
