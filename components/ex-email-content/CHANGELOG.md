# Changelog

## Unreleased

- IMAP: a connection closed by the mail server at logout, after all e-mails were read, no longer fails the run
  (it logs a warning). A connection lost while reading still fails it, now with a clear user error (CFTL-896).
- The test script `scripts/build_n_test.sh` runs the pytest tests, as the old CI did; with unittest it found 0
  tests (CFTL-997). No change to the component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
