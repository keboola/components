# Changelog

## Unreleased

- Tests: CI runs lint, static analysis and the unit tests. No change to the component.
- Copy only: shortDescription added, longDescription added, configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Build: install Debian packages from archive.debian.org, pin the PHP extension to `mailparse-3.1.3` (the last release for PHP 7.2) and install Composer 1 (the lock file needs it). The image did not build. Same PHP and Composer dependencies, so no change to the component.
