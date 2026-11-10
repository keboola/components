# Changelog

## Unreleased

- Storage table and column descriptions are written as Redshift table and column comments (`propagateDescriptions`, on by default); a failure only logs a warning.
- A failed load on Redshift Serverless reports the column and reason from SYS_LOAD_ERROR_DETAIL instead of failing on the missing STL_LOAD_ERRORS view. Provisioned clusters are unchanged.
- Tests drop their Storage bucket asynchronously, the only way Storage supports now.
- The image builds again: Debian 11 packages come from archive.debian.org.
- Tests run against the serverless test workgroup; the old test cluster no longer exists.
- CI: test settings point at the shared CI test project 2703.
