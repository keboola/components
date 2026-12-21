# Changelog

## Unreleased

- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.

- Catch-up: the folder now holds the code of the live tag 4.6.5 (reads config.json and falls back to config.yml, image build fix on the Debian archive). Version set to the live tag; nothing new is released.
- Tests: the Python, PHP and functional tests replay recorded Storage API and S3 traffic offline through the recording
  proxy, so pull requests need no Storage tokens. Live tests and re-recording run only when started by hand. No change
  to the component.
- Build: install Debian packages from archive.debian.org; the image did not build since the Debian release reached end of life. No change to the component.
