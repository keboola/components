# Changelog

## Unreleased

## 0.3.0

- Short throttling no longer fails a run: sends retry for about 90 s (6 retries, back-off up to 30 s) and the send timeout is 150 s. New optional row field Max Messages per Second (default 0 = off) sends evenly at or below that rate and caps the batch size. Test Connection is unchanged. A send that timed out may already have reached Azure, so a retry can deliver a batch twice (possible before, a little more likely now); map a stable Message ID column and enable duplicate detection to drop repeats.

## 0.2.0

- Repository move: the folder holds the code of the live 0.1.1 (optional per-row connection string, opt-in typed JSON values with empty-as-null, and a row-level Test Connection button); no change in behaviour, and this is the first image built from this repository.
- Progress line every 60 s on long runs, SDK retry and throttling lines hidden and counted (shown again in debug mode), the sent count on every end, and a terminate (SIGTERM) now stops before the next send and reports the confirmed count.
