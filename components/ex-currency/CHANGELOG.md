# Changelog

## Unreleased

- Rewritten in Python from the PHP curated-data extractor; this folder now serves only `keboola.ex-currency`.
  The three data sets are fixed, so a run no longer lists the source project's tables or reads their metadata.
  The output file is byte-identical to version 1.1.1 for all three data sets, and a run stays at about 73 MB of
  the app's 100 MB memory limit.

## 1.1.1

- Last PHP release (keboola/curated-data-extractor), shared with `keboola.ex-curated-data`.
