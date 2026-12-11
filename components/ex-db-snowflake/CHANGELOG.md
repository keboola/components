# Changelog

## Unreleased

- Fix incremental fetching on `TIMESTAMP_LTZ` and `TIMESTAMP_TZ` columns so state is stored in UTC with explicit offset and full nanosecond precision (`YYYY-MM-DD HH24:MI:SS.FF9 TZH:TZM`) and compared with `TO_TIMESTAMP_TZ`, eliminating session-timezone overlap/skipping while staying backward compatible with existing offset-less state (SUPPORT-18410).

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- CI: `component.yml` names the 1Password source of each test secret (`ci.secret_sources`).

## 6.18.0

- Snowflake table, view and column comments are written as descriptions to the output tables and columns in Storage; turn it off with `propagateDescriptions: false` in the row configuration (ported from the old repository, never released there).
- Tests: the table list without a schema includes the PLATFORM_TEST tables that the platform test reads.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
