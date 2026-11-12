# Changelog

## Unreleased

- Build: Debian 10 packages come from archive.debian.org; deb.debian.org no longer serves them, so `apt-get` failed with 404. Same packages, no change to the component.
- Tests: run against Elasticsearch 7.1.1 instead of 1.3; the `elasticsearch:1.3` image no longer pulls (old manifest format). The old CI also tested 7.1.1.
