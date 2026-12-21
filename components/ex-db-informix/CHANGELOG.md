# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Build: Debian 11 packages come from archive.debian.org; deb.debian.org no longer serves them, so `apt-get` failed with 404. Same packages, no change to the component.
- Build: the driver download uses the official `amazon/aws-cli:2.13.0` image instead of `quay.io/keboola/aws-cli`, which current Docker can no longer pull (old image manifest format). The download names the bucket's region (`us-east-1`): without it, aws-cli asks the instance metadata service for a region, which fails on GitHub's runners. No change to the component.

