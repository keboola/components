# Changelog

## Unreleased

## 1.4.12

- Fix: a query that selects blob (base64) fields, which Salesforce Bulk API 2.0 rejects as a malformed request, now fails the job with a clear user error telling the user to remove those fields, instead of an unhandled exception. Ported from keboola/component-salesforce-v2#9.
- Catch-up: the folder now holds the code of the live tag 1.4.11 (a warning about the retirement of the two username and password login methods). Version set to the live tag; nothing new is released.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
