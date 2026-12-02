# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added, configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Tests: the two mailbox tests are wired to replay recorded Gmail traffic offline through the recording proxy, one
  cassette per test. Their expected output (message ids, headers, text parts) moved from the test code to
  `tests/fixtures`, which record mode writes from the mailbox it records. The tests read only two seed emails
  (`tests/vcr-seed.md`): every query is restricted to the label `keboola-vcr-test` and a seed subject, and the tests
  assert what the seed defines. The cassettes keep only the Subject, Date and Content-Type mail headers and redact
  email and IP addresses, snippets, raw messages and attachment data. Recorded locally from a test mailbox with
  the two seed emails; the tests replay offline without credentials. No change to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
