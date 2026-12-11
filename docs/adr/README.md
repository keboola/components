# Architecture decision records (ADRs)

An ADR records one important architectural decision: what we chose, why, and what we considered and rejected.
It lets a teammate or a newcomer agent understand a choice without the original ticket, PR or chat.

## When to write one

Write an ADR when a change is hard to reverse or shapes other work, for example:

- a contract between components (API shapes, data schemas, storage layout),
- how the product is built, tested, deployed or priced,
- a new dependency, service, storage engine or LLM usage pattern,
- anything that overturns an earlier ADR.

Small, local, easy-to-change choices do not need one; the PR description is enough.

## Rules

- **One decision per file:** `docs/adr/NNNN-<short-slug>.md`, numbered in order (`0001`, `0002`, ...).
  `scripts/next-adr.sh` prints the next free number (highest on `origin/main`, in your worktree and in open PRs,
  plus one). Take the next free number on rebase if someone merged one first.
- **Same PR as the change** it describes, so code and reasoning land together.
- **Considered and rejected is required.** List every real alternative and the concrete reason it lost
  (cost, time, a hard rule, evidence). An ADR with only the chosen option is incomplete.
- **Superseding:** an ADR that overturns an earlier one lists it under `Supersedes`. In the same PR, set the
  old ADR's status to `Superseded by ADR-NNNN` and leave the rest of the old file unchanged. Never delete or
  rewrite an accepted ADR; history is the point. One exception: redacting an internal name without
  changing the decision is allowed.
- **Addendum:** a narrow change to an accepted decision may go to the end of its file as `## Addendum <date>:
  <change>`, with its own status, context, decision and rejected options. The text above it stays as it was;
  where they differ, the addendum wins once it is Accepted.
- **Status follows the team rule on decisions:** an agent writes `Proposed`. It becomes `Accepted` only when
  the human confirms the team agreed. The architect agent triages tasks against Accepted ADRs only.
- Link evidence: the product spec (quote it), tickets, PRs, measurements. Mark estimates as estimates.

## Template

```markdown
# ADR-NNNN: <decision in a few words>

- **Status:** Proposed | Accepted | Superseded by ADR-NNNN
- **Date:** YYYY-MM-DD
- **Ticket / PR:** <ticket key or URL>, <PR URL>
- **Supersedes:** ADR-NNNN (or "none")

## Context

The problem and the forces: hard rules, constraints, what exists today.

## Decision

What we do, stated so that someone can check the code against it.

## Considered and rejected

- **<Option>:** what it is; why rejected.
- **<Option>:** what it is; why rejected.

## Consequences

What gets easier, what gets harder, what follow-up work this creates.
```
