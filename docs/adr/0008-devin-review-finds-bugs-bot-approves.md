# ADR-0008: Devin Review finds bugs on the draft, the PR reviewer bot approves after it

- **Status:** Accepted (confirmed by the repo owner in chat, 2026-11-25)
- **Date:** 2026-11-25
- **Ticket / PR:** CFTL-995, keboola/components#421; spend-limit bullets: CFTL-1002
- **Supersedes:** none

## Context

Every PR needs one approval (org ruleset). `keboola-pr-reviewer-bot` gives it: it judges risk and impact and starts
when a PR is marked ready for review. It is not built to find bugs line by line and posts no inline comments.
The kit told agents to answer Copilot's review on the draft, but Copilot reviewed none of the PRs checked
(quota). Devin Review (Cognition) already reviewed 8 PRs in this repo for authors who had enrolled themselves.
It found 3 real bugs; the bot had approved 2 of them (keboola/components#263, #259).

On 2026-11-25 Devin Review was turned on for the whole repository: every push after the PR is created, drafts
included, with a cost cap per PR. Devin reports on the commit status `Devin Review` (`pending`, then `success`
when it finishes, also when it found something) and posts findings as inline review threads. It never approves
and never answers a reply. The private repository that uses this kit as `public/` has no Devin.

## Decision

- Devin Review is the automated bug finder; the bot stays the approver. Devin's findings never approve a PR.
- Devin reviews the draft. `scripts/ready-pr.sh` marks a PR ready, and re-requests the bot after fix commits,
  only when the `Devin Review` status on the head commit is `success`, at least 120 s old, not skipped, and no
  review thread is open. So the bot always judges a head Devin has finished with.
- This applies to the repositories in `SHIP_DEVIN_REPOS` (`scripts/ship.config.sh`); elsewhere the scripts skip it.
- What Devin reports as a bug and what as a suggestion is in `REVIEW.md` at the root.
- An agent opens a PR only for finished, gated work, because Devin reviews it from the first push. The one
  exception: a slice parked after its fix budget stays a draft PR with its open findings.
- An agent may post `/devin review` once, only when Devin has posted no status 10 min after a push (a dropped
  webhook) and no earlier commit of the PR got a spend-limit skip. Otherwise a human decides.
- When Devin skips a review because a spend limit is reached (the PR's cap or the organization's credits), it
  posts a `success` status that says so. The agent stops and hands the PR to a human, who raises the limit,
  re-enables auto-review for the PR in Devin, or marks the PR ready by hand. A manual review would cost past the cap.

## Considered and rejected

- **Devin on ready, like the PR reviewer bot:** both would start at the same moment; the bot could approve before
  Devin finds a bug, and `merge-pr.sh` does not check open threads. Rejected by the repo owner.
- **Keep Devin on ready and change the bot to wait for Devin:** a change in another repository; until then the
  approval would come first. Rejected for now.
- **Copilot, with more quota:** it did not run on our PRs, and the bot already covers risk. Rejected.
- **Let Devin approve (an approval bridge, as another Keboola repo does):** that repo saw self-approval by
  resolving Devin's threads and PRs stuck when the status turned green without a review. The bot already
  approves here. Rejected.
- **Park unfinished work as a pushed branch without a PR:** saves a Devin review of known broken code, but hides
  the work from the PR list. The repo owner chose the draft PR.

## Consequences

- A PR waits for Devin before it can be ready: usually a few minutes, seen up to about 40 min.
- Each push to a PR costs a Devin run (incremental after the first); fixes of one round go in one push.
- Disputed findings: the agent replies with evidence and resolves the thread itself, because Devin does not answer.
- The private repository needs its own decision before Devin is enabled there.
