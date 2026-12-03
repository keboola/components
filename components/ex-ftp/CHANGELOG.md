# Changelog

## Unreleased

- Image builds again: apt reads the Debian archive; base image (`php:7.4-cli`) and PHP 7.4 version unchanged. (CFTL-953)
- Tests only: the functional test `simple-run-with-disabled-ssh` expects the state file again (lost in the move to this repo), and `verify` builds only the `app` image, so CI no longer races on `keboola/ex-ftp`. (CFTL-956)
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
