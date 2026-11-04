# Changelog

## Unreleased

- Tests: the Google Drive tests are wired to replay recorded traffic offline through the recording proxy, one
  cassette per test method including the clean-up in `setUp()`. The dated file names of the create action and the
  dated Drive searches of the tests are masked for request matching. Cassettes are not recorded yet (the stored
  Google token is no longer valid). No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
