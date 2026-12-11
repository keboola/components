# Changelog

## Unreleased

- Max Duration now counts from the start of the run, not from the start of reading: it includes deleting the previous defer_commit run's deferrals and the orphan recovery. In complete, receive_and_delete and peek mode the effect is a few seconds less read time. In defer_commit mode a long recovery now ends successfully at Max Duration, imports what it recovered and saves the state, instead of running into the job timeout (which imports nothing and saves nothing, so the next run repeated the work). What the commit did not delete stays DEFERRED and is carried to the next run, which deletes it first; the orphan scan logs how many orphans are left (`orphans_left` in the run summary).
- Terminate now also stops the deletion of the previous run's deferrals and the orphan scan at the next Service Bus call, and the retry and empty-receive waits end at once.

## 0.2.0

- Progress log: one `Progress:` line every 60 s in every phase (commit of the previous run, orphan scan, receive, peek) with the counts, msg/s and throttling signs; the run summary has a new `msg_per_s` token.
- Terminate: SIGTERM now stops the run at once. After the signal the run completes, defers or dead-letters no further message it received, the log names how many messages the run already removed from the entity, no state is saved, the summary shows `stop=terminated` and the job fails. A terminated job imports no tables.
- A value out of range in the Advanced Options section no longer fails the run while Advanced Options is off; the section is ignored, as documented.
- Tests: the check of the Developer Portal links expects the links to this repository.
- Repository move: the folder holds the code of the live 0.1.1 (an optional per-row connection string, row-level Test Connection with a data-plane fallback, and a clear message when no credentials are set); no change in behaviour, and this is the first image built from this repository.
