# Changelog

## Unreleased

- When Microsoft still answers 429, 500, 502 or 503 after all retries, the job or button now ends with the user error "Microsoft is temporarily unavailable, try again later" (exit code 1, no alert to the team) instead of an internal error (exit code 2). Error bodies that are not JSON no longer skip the retries.
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Catch-up: version set to 1.5.0, the live tag `v1.5.0`. The folder already holds that code (#112). Nothing new is released.
- Tests: the datadir tests replay recorded HTTP traffic offline through the recording proxy, so pull requests need
  no OAuth credentials. Live tests and re-recording run only when started by hand. No change to the component.
- Tests: the recording proxy and its PHP hook use released versions (keboola.vcr 0.8.0, keboola/php-vcr-tests 0.1).
