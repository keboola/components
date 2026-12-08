# Changelog

## Unreleased

- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Tests: functional tests that replay recorded LinkedIn API calls (VCR). No change for configurations.

## 0.4.0

- Posts row: optional "Download Post Statistics" adds a `post_statistics` table with a dated daily snapshot of each post's statistics (impressions, unique impressions, clicks, likes, comments, shares, engagement rate). Off by default.
- Catch-up: the folder now holds the code of the live tag 0.3.5 (stable post output columns when optional fields are missing, and keboola.http-client pinned to 1.0.0 to avoid double-encoded post URNs). Version set to the live tag; nothing new is released.
