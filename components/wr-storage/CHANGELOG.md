# Changelog

## Unreleased

- Release metadata: `keboola.wr-telemetry-data`, `keboola.wr-telemetry-data-migration` now move with `keboola.wr-storage`. They run the same image, and the old repository set the same tag on them; a release now does the same (`imageFrom`). No change to the component.
- Tests: the Storage writer tests replay recorded Storage API and file-upload traffic of the AWS and Azure test
  stacks offline through the recording proxy, so pull requests need no Storage tokens. Live tests and re-recording
  run only when started by hand. No change to the component.

- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
- CI: test settings point at the shared CI test project 2703 and 3820.
