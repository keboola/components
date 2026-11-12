# Changelog

## Unreleased

- Fix: template reports now send the time range as query parameters, as the Pinterest API requires, instead of a
  JSON body. Before, creating a report from a template could fail.
- Fix: an empty or unparsable time range ("From" / "To") now fails with a clear user error.
- Pinterest gateway errors 502 and 504 are retried.
