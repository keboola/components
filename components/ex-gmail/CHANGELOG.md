# Changelog

## Unreleased

- Tests: the two mailbox tests are wired to replay recorded Gmail traffic offline through the recording proxy, one
  cassette per test. Their expected output (message ids, headers, text parts) moved from the test code to
  `tests/fixtures`, which record mode writes from the mailbox it records, so the tests can be recorded from a
  dedicated test mailbox instead of a person's mailbox. Mail headers that the tests do not read are redacted in the
  cassettes. Cassettes are not recorded yet (the stored Google token is no longer valid). No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
