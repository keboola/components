# Changelog

## Unreleased

- Output tables get descriptions from the Telemetry Data docs (`KBC.description`), written only where "Managed by Keboola" is on.
- New opt-in parameter `columnDescriptions` (default `false`) also writes column descriptions; `dst_*` system columns get none.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
