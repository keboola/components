# Changelog

## Unreleased

- A column configured without `size` no longer fails the run; it is created with the default length of its type.

## 4.6.0

- Storage table and column descriptions are written as Snowflake table and column comments after each load (configuration row option `propagateDescriptions`, on by default); an existing comment is never cleared and a failure only logs a warning. Tests authenticate the Snowflake test user with key-pair instead of password.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
