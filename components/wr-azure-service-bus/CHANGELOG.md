# Changelog

## Unreleased

## 0.2.0

- Repository move: the folder holds the code of the live 0.1.1 (optional per-row connection string, opt-in typed JSON values with empty-as-null, and a row-level Test Connection button); no change in behaviour, and this is the first image built from this repository.
- Progress line every 60 s on long runs, SDK retry and throttling lines hidden and counted (shown again in debug mode), the sent count on every end, and a terminate (SIGTERM) now stops before the next send and reports the confirmed count.
