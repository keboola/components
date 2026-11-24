# Changelog

## Unreleased

- Image builds again: apt reads the Debian archive; base image (`php:7-cli`) and PHP 7 version unchanged. (CFTL-953)
- CI: the tests also get the two backend secrets they read (`BIGQUERY_BACKEND_PRIVATE_KEY`, `SNOWFLAKE_BACKEND_DB_PASSWORD`); names only, no values. (CFTL-953)
- CI: test settings point at the shared CI test project 2703.
