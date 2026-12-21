# ADR-0011: Adoption of a folder is stored as flags per group of checks, never a gate

- **Status:** Accepted (by the repo owner, 2026-12-14: asked "switch ADR-0011 from Proposed to Accepted?", answer:
  "Ano, Accepted")
- **Date:** 2026-12-11
- **Ticket / PR:** CFTL-1168
- **Supersedes:** none

## Context

Every folder is a snapshot of its old repo ([migration](../migration.md)). Whether the snapshot lost files, left
pull requests behind in the old repo, or runs fewer tests than before is known only after someone checks. Until
now one line, `monorepo_migration: checked`, said that someone checked all of it at once. Nobody did that for
almost any folder: the full check is long, and a PR that checked or fixed only one part (for example the tests)
had no place to record it.

Some parts of the check a tool can compute from the repo (the image builds and starts, a lock file, a held
folder, the live tag, the Developer Portal, secret sources). Others are a person's decision (a file left out on
purpose, an old pull request dropped, a weakened test that has a reason).

## Decision

- `monorepo_migration` in `component.yml` is a map with one flag per group of checks that needs a person's
  decision: `files`, `old_prs`, `tests`. What a tool can compute gets no flag.
- A flag is `open` (a finding waits for a decision) or `decided` (every check of the group was done; each finding
  has a fix or a written decision). No flag: nothing recorded. No other value.
- A PR that checks or fixes a whole group sets its flag, also when it found nothing: the flag is the record that
  someone looked. The evidence goes into the PR description (section `## Adoption`).
- A flag is never deleted. The only changes are `open` -> `decided`, and `decided` -> `open` with a reason.
- A missing or `open` flag never blocks a change, a release or a bot; it is only shown. Adoption is not the task
  of an agent working on something else.
- The single value `checked` is replaced; the folders that have it move to the flags.

## Considered and rejected

- **Keep one `checked` line.** Rejected: it records only a full check, so partial checks done in ordinary PRs are
  lost, and almost no folder ever gets it.
- **Store `decided` only when a check found something** (a missing flag then means "nothing to decide"). Rejected
  for now: without an earlier list of findings per folder, a missing flag cannot tell "nothing found" from "nobody
  looked", and a clean check would leave no record.
- **A flag for every check, also the computed ones.** Rejected: a stored copy of a computable fact goes stale;
  tools compute those.
- **A flag for CI secrets.** Rejected: `ci.secret_sources` in `component.yml` already shows it, and adding sources
  also writes how to renew each credential ([move CI secrets](../../agents/playbooks/move-ci-secrets.md)).
- **Block a release while a flag is `open`.** Rejected: a support fix must never wait for adoption.

## Consequences

- Most folders have no flags today; tools read `component.yml` the same with or without them (tested in
  `tools/tests/test_adoption_flags.py`).
- Nothing checks the values or a deleted flag yet; that the evidence is true, no mechanism ensures.
