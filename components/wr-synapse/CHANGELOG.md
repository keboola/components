# Changelog

## Unreleased

- Image builds again: apt reads the Debian archive; base image (`php:7.4-cli`) and PHP 7.4 version unchanged. (CFTL-953)
- CI: the tests get `STORAGE_API_TOKEN`, the only secret they read; names only, no values. (CFTL-953)
