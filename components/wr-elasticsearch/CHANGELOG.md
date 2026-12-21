# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Build: Debian 10 packages come from archive.debian.org; deb.debian.org no longer serves them, so `apt-get` failed with 404. Same packages, no change to the component.
- Tests: run against Elasticsearch 7.1.1 instead of 1.3; the `elasticsearch:1.3` image no longer pulls (old manifest format). The old CI also tested 7.1.1.
