# Changelog

## Unreleased

- Local run files returned from the old repository: the sample `data/config.json` (placeholder token) and
  `data/in/tables/passes.csv`, lost at the import because `.gitignore` matches them. Not in the image; no change to
  the component.
- Code style only: the lint check of the folder passes again (modern type hints, the standard library `mock` in the
  tests). The component behaves as before (CFTL-1028).
