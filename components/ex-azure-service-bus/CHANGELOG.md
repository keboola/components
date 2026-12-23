# Changelog

## Unreleased

## 0.3.0

- Max Duration now counts from the start of the run, not from the start of reading: it includes deleting the previous defer_commit run's deferrals and the orphan recovery. In complete, receive_and_delete and peek mode the effect is a few seconds less read time. In defer_commit mode a long recovery now ends successfully at Max Duration, imports what it recovered and saves the state, instead of running into the job timeout (which imports nothing and saves nothing, so the next run repeated the work). What the commit did not delete stays DEFERRED and is carried to the next run, which deletes it first; the orphan scan logs how many orphans are left (`orphans_left` in the run summary).
- Terminate now also stops the deletion of the previous run's deferrals and the orphan scan at the next Service Bus call, and the retry and empty-receive waits end at once.
- A run that stops (Max Messages, Max Duration, Stop at job start) now writes the messages it has already received instead of giving them back, so it can end slightly above Max Messages (by at most Prefetch Count + 1). It no longer asks Service Bus for extra messages at the stop, so none stay locked and none are dead-lettered on an entity with a low max delivery count.
- Faster defaults: a configuration with Advanced Options off now reads with batch size 100 and prefetch count 50 (it was prefetch 1), about 12 times faster on a distant namespace (20 to 248 messages per second measured). Up to 151 messages are locked at once instead of 102. `receive_and_delete` stays at prefetch 1; a prefetch above Max Messages is lowered to it, so a run ends at most that many messages above Max Messages. The prefetch warning now appears only above 50, and a Delete On Receive row reads with 1 whether Prefetch Count is unset or the form default 50; any other value above 1 is refused with the fix named.

## 0.2.0

- Progress log: one `Progress:` line every 60 s in every phase (commit of the previous run, orphan scan, receive, peek) with the counts, msg/s and throttling signs; the run summary has a new `msg_per_s` token.
- Terminate: SIGTERM now stops the run at once. After the signal the run completes, defers or dead-letters no further message it received, the log names how many messages the run already removed from the entity, no state is saved, the summary shows `stop=terminated` and the job fails. A terminated job imports no tables.
- A value out of range in the Advanced Options section no longer fails the run while Advanced Options is off; the section is ignored, as documented.
- Tests: the check of the Developer Portal links expects the links to this repository.
- Repository move: the folder holds the code of the live 0.1.1 (an optional per-row connection string, row-level Test Connection with a data-plane fallback, and a clear message when no credentials are set); no change in behaviour, and this is the first image built from this repository.
