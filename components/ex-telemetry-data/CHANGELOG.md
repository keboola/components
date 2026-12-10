# Changelog

## Unreleased

- Snowflake ODBC driver 3.18.0 -> 4.4.0 (DMD-3408), the 3.x driver is flagged by Snowflake Trust Center. Hosts with underscores keep working. Error messages from Snowflake now carry the driver prefix.

## 2.18.1

- Releases from the monorepo again (CFTL-1030). The next release ships the Snowflake ODBC driver 3.18.0 (was 3.10.0 in production v2.17.0); login with password or key pair works as before.
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
