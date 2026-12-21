# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added, configurationDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Build: install Debian packages from archive.debian.org and pin `xdebug-3.1.6` (the last release for PHP 7.3). The image did not build. Same Composer dependencies, so no change to the component.
