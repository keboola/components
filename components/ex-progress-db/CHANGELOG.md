# Changelog

## Unreleased

- Build: Debian 11 packages come from archive.debian.org; deb.debian.org no longer serves them, so `apt-get` failed with 404. Same packages, no change to the component.
- Build: download the ODBC driver at build time from the drivers bucket, as ex-db-db2 does; remove the bundled copy.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
