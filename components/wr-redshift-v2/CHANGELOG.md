# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

## 1.5.0

- Write Storage table and column descriptions as Redshift comments, per-table toggle `propagateDescriptions` (default on) (DMD-2778).
- A failed load on Redshift Serverless reports the column and reason from SYS_LOAD_ERROR_DETAIL instead of failing on the missing STL_LOAD_ERRORS view. Provisioned clusters are unchanged.
- Tests drop their Storage bucket asynchronously, the only way Storage supports now.
- The image builds again: Debian 11 packages come from archive.debian.org.
- Tests run against the serverless test workgroup; the old test cluster no longer exists.
- CI: test settings point at the shared CI test project 2703.
