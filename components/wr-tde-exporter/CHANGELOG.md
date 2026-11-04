# Changelog

## Unreleased

- Tests: the Python, PHP and functional tests replay recorded Storage API and S3 traffic offline through the recording
  proxy, so pull requests need no Storage tokens. Live tests and re-recording run only when started by hand. No change
  to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
