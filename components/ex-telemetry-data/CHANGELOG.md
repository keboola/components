# Changelog

## Unreleased

- CI probe for CFTL-1030 (never merged): run verify and the platform test of the held 2.18.0 code.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
