# Changelog

## Unreleased

- New table option `tableType` (`native` by default, or `iceberg`): with `iceberg` the writer creates Snowflake-managed Iceberg tables (optional external volume, base location and partitioning) and a full load replaces the rows with `INSERT OVERWRITE` instead of a table swap. A missing primary key on an existing Iceberg table is now added with `ALTER ICEBERG TABLE`; before, the job failed.

## 4.6.0

- Storage table and column descriptions are written as Snowflake table and column comments after each load (configuration row option `propagateDescriptions`, on by default); an existing comment is never cleared and a failure only logs a warning. Tests authenticate the Snowflake test user with key-pair instead of password.
- Build: Snowflake's signing keys come from Snowflake's repository; the public keyservers are only a fallback (they often fail).
- Tests log in to Snowflake with the key pair; the test user's password no longer works without MFA.
