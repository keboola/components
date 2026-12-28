# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
- Snowflake ODBC driver updated from 3.18.0 to 4.4.0 (downloaded from the Snowflake GitHub release, sha256 checked); hostnames with underscores keep working (`preserve_underscores_in_hostname`, added by keboola/db-adapter-snowflake 1.7.1, was 1.5.1). Snowflake error messages now carry the `[Snowflake][Snowflake ODBC Driver][Snowflake]` prefix.

## 1.6.0

- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
- CI: test settings point at the shared CI test project 123.
- Storage table and column descriptions are written as Snowflake table and column comments (`propagateDescriptions`, on by default; a failure is only a warning).
