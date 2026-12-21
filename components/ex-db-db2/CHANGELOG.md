# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Tests: the test database is IBM's Db2 Community image 11.5 (`icr.io/db2_community/db2`) instead of `quay.io/keboola/db2express-c-docker`, which current Docker can no longer pull (old image manifest format). The tests wait until the database accepts connections. No change to the component.
- Build: the driver download uses the official `amazon/aws-cli:2.13.0` image instead of `quay.io/keboola/aws-cli`, which current Docker can no longer pull (old image manifest format). The download names the bucket's region (`us-east-1`): without it, aws-cli asks the instance metadata service for a region, which fails on GitHub's runners. No change to the component.

