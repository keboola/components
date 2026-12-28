# ADR-0012: ex-azure-service-bus: delivery semantics of the settlement modes

- **Status:** Proposed
- **Date:** 2026-12-21
- **Ticket / PR:** CFTL-1157 (part 4)
- **Supersedes:** none (relies on [ADR-0010](0010-production-effect-change-states-release-owns.md): the PR states
  its effect after release)

## Context

The extractor `keboola.ex-azure-service-bus` has four settlement modes (`source.settlement_mode`). They differ in
when a message leaves Service Bus and what is lost when a run does not end well. Users pick a mode without a single
place that says what each one promises.

Platform facts, from platform code and one live test on the Kubernetes executor (the Docker-in-Docker path is
known from code only):

- **Terminate:** no output mapping, not even for `write_always` tables, and no state.
- **Timeout or exit code other than 0:** only `write_always` tables are imported, and no state.
- **State** is stored only when every step, including the output mapping, succeeded.

The platform offers no output mapping after a terminate: a terminate is a deliberate, immediate stop. So a message
the run already removed from Service Bus before a terminate cannot be written to Storage any more.

Only `defer_commit` avoids that window: it removes a message one run later, when the input state proves the import.
Before this ADR it was not safe to recommend, for three reasons found in the code:

- After a run that lost its state, the next run deleted the already-gone stored set by bisection: 499 calls per
  250 messages.
- Orphan recovery stopped at a fixed 5,000 messages, without saying how many were left.
- A max delivery count of 1 or 2 defeats it silently (the orphan guard is "max delivery count minus 1", and a fresh
  orphan already has delivery count 1).

## Decision

### 1. Per mode: when a message is deleted, the guarantee, the loss windows, when to use it

| Mode | Deleted when | Guarantee | Loss windows | Use when |
|---|---|---|---|---|
| `complete` (default) | after each batch is written locally | at-least-once for failures before a batch is settled | a terminate loses every batch already deleted; a failed import of the `write_always` table loses them; a hard kill during a write can break the import [estimate] | `defer_commit` is ruled out (sessions, shared entity) and the terminate loss is accepted. The terminate log names the count removed. |
| `defer_commit` | at the start of the next run, whose input state proves the import | at-least-once end to end, if all conditions below hold | see below | exclusive consumer, no sessions: the recommended mode |
| `receive_and_delete` | by the broker, on delivery | at-most-once | a crash between receive and write loses the batch, plus everything of `complete` | only when loss is acceptable |
| `peek` | never | non-destructive | messages removed by others or by TTL before the peek are never seen | branches, mirroring |

`defer_commit` keeps its guarantee only if all of these hold:

- the entity has an exclusive consumer (no other application defers there);
- no sessions (recovery of a failed run is impossible on session entities);
- a plain entity (recovery is best-effort on partitioned entities and sub-queues);
- the max delivery count is at least 3;
- an orphan is recovered before its message TTL ends.

Loss and residue windows of `defer_commit`:

- another application's deferrals on a shared entity are taken as own, extracted and deleted;
- TTL: an orphan received after its TTL is dropped (or dead-lettered), its row is never written;
- the guard: each unfinished recovery costs an orphan one delivery; at max delivery count minus 1 it stays
  DEFERRED and is listed in a warning;
- a development branch acts as a second consumer (its state is separate).

### 2. Mechanisms that keep `defer_commit` robust

- **The state is the proof of import.** The next run deletes only what its input state names.
- **One run deadline** (Max Duration from the start of the run) bounds the commit, the orphan scan and the receive.
  A commit cut by the deadline is carried to the next run.
- **Recovery is bounded only by the deadline, the state budget and terminate.** The page cap counts consecutive
  pages without a recoverable orphan (20 pages of 250), not pages in total.
- **Every incomplete recovery says how much is left:** recovered X, and "about / at least Y left" or "not checked
  after sequence number S", and `orphans_left` in the run summary.
- **An already-gone set is deleted cheaply** on a plain entity: one peek tells which numbers still exist, only those
  are requested (bisection stays as the fallback and for other entity types). The commit still requests only
  sequence numbers of the stored set.
- **A run warning names a max delivery count that defeats recovery** (1 or 2, when read from the entity metadata).
- **The default stays `complete`** for existing configurations (hard rule 1 of the repository). New configurations
  choose a mode explicitly; the form change is a separate task (part 5), and its texts must match the table above.

## Considered and rejected

- **Platform change (output mapping after a terminate):** not available; a terminate is meant to be immediate.
- **Silently switching the default to `defer_commit`:** it moves the risk to sessions, shared entities and TTL
  without the user knowing, and breaks existing configurations.
- **Import through the Storage API during the run:** bypasses the output mapping, branches and lineage, and needs a
  project token.
- **A streaming service or a function instead of the job:** out of scope by owner decision.
- **Keeping the fixed 5,000 cap and only logging it:** it leaves a terminated large run unrecoverable in one
  go and the cap was arbitrary; the real bounds are the deadline and the state budget.

## Consequences

- Recovery runs at about 8-10 messages per second (one settle request per message on the management link, SDK
  7.14.3; measured once on a test namespace) and before new messages are read. A terminate that leaves N orphans
  stalls new reads for about N / 9 seconds, spread over runs. Example: about 100,000 orphans take about 3 hours.
  This is no loss, but a stall; whether it is acceptable for recommending the mode is for the owner to decide.
- Follow-up (separate issue): faster orphan recovery, either by writing the rows straight from the peek and adding
  the sequence numbers to the pending set without receive and defer, or by receiving by sequence number without the
  re-defer. Both change the orphan scan design and need live checks first.
- The state format is unchanged: older and newer versions read each other's `pending_commit`, so a rollback works.
- The effect in production after release is stated in the PR (ADR-0010).
