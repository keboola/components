# Changelog

## Unreleased

- Local run files under `data/` returned from the old repository (the template's sample input and output), lost
  at the import because `.gitignore` matches them. The image copies the folder, so they land in `/code/data/`; the
  platform mounts its own `/data`, so runs do not change.
- Image builds again: apt reads the Debian archive; base image (`python:3.8.6-slim`) and Python 3.8.6 version unchanged. (CFTL-953)
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
