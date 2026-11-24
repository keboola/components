# Changelog

## Unreleased

- Image build: Debian 11 (bullseye) packages now come from archive.debian.org (the base image, PHP 7.4, is unchanged); check a real configuration before the next release.
- Tests: the wrong-certificate test resolves the Google IP at run time instead of a hardcoded IP that no longer answers.
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
- CI: test settings point at the shared CI test project 2703.
