# Changelog

## Unreleased

- Image builds again on Debian 9 without apt (its archive keys have expired): every library has the version of the released image 0.11.0.
- Import: the code now matches tag 0.11.0, the version the platform runs (per-table incremental load mode,
  unbuffered cursor when the row limit is 0). The first import took the old repository's default branch, which lacks
  this tag. The folder's CI and Developer Portal link files stay from that branch. No change to the running component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
