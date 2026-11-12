# Changelog

## Unreleased

- Build: Debian 11 packages come from archive.debian.org; deb.debian.org no longer serves them, so `apt-get` failed with 404. Same packages, no change to the component.
- Tests: the invalid-certificate test points keboola.com at 1.1.1.1; the Google address it used no longer answers on port 443.
- CI: test settings point at the shared CI test project 2703.
