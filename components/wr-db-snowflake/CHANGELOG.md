# Changelog

## Unreleased

- Snowflake ODBC driver 3.18.0 -> 4.4.0 (GitHub release, sha256 checked); keboola/db-adapter-snowflake 1.5.1 -> 1.7.1, which adds `preserve_underscores_in_hostname=true` to the connection string, so hosts with underscores keep working. Snowflake error messages now carry the `[Snowflake][Snowflake ODBC Driver][Snowflake]` prefix.

## 4.6.0

- Storage table and column descriptions are written as Snowflake table and column comments after each load (configuration row option `propagateDescriptions`, on by default); an existing comment is never cleared and a failure only logs a warning. Tests authenticate the Snowflake test user with key-pair instead of password.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
