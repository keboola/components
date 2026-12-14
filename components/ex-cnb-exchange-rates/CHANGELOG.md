# Changelog

## Unreleased

- CI: every test image of this folder now runs a test configuration in a Keboola test project (fixed past dates,
  public CNB API). Its Storage token comes from 1Password (`ci.secret_sources`). No change to the component.

## 1.0.7

- Rates are now downloaded from `api.cnb.cz`. The previous source, `www.cnb.cz`, has been reachable only from Czech and
  Slovak networks since 2026-12-11, so jobs timed out. The output table, its columns and the rate format are unchanged.
- When the CNB API is unavailable, the job retries each date up to 5 times and then fails with a clear user error
  instead of an internal error. Before, a date answered with some HTTP errors (for example 403 or 503) was
  skipped without a warning.
- Dates before 1991-01-01 (the first published rates) return no rows. Before, they returned the latest rates
  under the requested date.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
