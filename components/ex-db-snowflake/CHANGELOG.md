# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- CI: `component.yml` names the 1Password source of each test secret (`ci.secret_sources`).

## 6.18.0

- Snowflake table, view and column comments are written as descriptions to the output tables and columns in Storage; turn it off with `propagateDescriptions: false` in the row configuration (ported from the old repository, never released there).
- Tests: the table list without a schema includes the PLATFORM_TEST tables that the platform test reads.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
