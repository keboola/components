# Changelog

## Unreleased

- Fix: `tables[].id` is accepted as an integer or as a string of digits (for example `"0"`), as sent by the UI or API; negative, non-numeric and empty values are rejected with a clear message (ported from the archived google-sheets-writer#61).
