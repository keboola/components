# Changelog

## Unreleased

- An entity with max delivery count 1 or 2 reads with prefetch 1 unless Prefetch Count is set (the form default 50 does not count as set), so a stop cannot dead-letter the buffered messages; the run logs it. An unreadable max delivery count changes nothing.
- Faster defaults: a configuration with Advanced Options off now reads with batch size 100 and prefetch count 50 (it was prefetch 1), about 12 times faster on a distant namespace (20 to 248 messages per second measured). Up to 151 messages are locked at once instead of 102. `receive_and_delete` stays at prefetch 1; a prefetch above Max Messages is lowered to it, so a stop abandons no more messages than the run may read. The prefetch warning now appears only above 50, and a Delete On Receive row reads with 1 whether Prefetch Count is unset or the form default 50; any other value above 1 is refused with the fix named.

## 0.2.0

- Progress log: one `Progress:` line every 60 s in every phase (commit of the previous run, orphan scan, receive, peek) with the counts, msg/s and throttling signs; the run summary has a new `msg_per_s` token.
- Terminate: SIGTERM now stops the run at once. After the signal the run completes, defers or dead-letters no further message it received, the log names how many messages the run already removed from the entity, no state is saved, the summary shows `stop=terminated` and the job fails. A terminated job imports no tables.
- A value out of range in the Advanced Options section no longer fails the run while Advanced Options is off; the section is ignored, as documented.
- Tests: the check of the Developer Portal links expects the links to this repository.
- Repository move: the folder holds the code of the live 0.1.1 (an optional per-row connection string, row-level Test Connection with a data-plane fallback, and a clear message when no credentials are set); no change in behaviour, and this is the first image built from this repository.
