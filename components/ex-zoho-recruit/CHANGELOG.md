# Changelog

## Unreleased

- Local run files under `data/` returned from the old repository (sample config with an empty token, the
  template's sample input and output), lost at the import because `.gitignore` matches them. The image copies the
  folder, so they land in `/code/data/`; the platform mounts its own `/data`, so runs do not change.
