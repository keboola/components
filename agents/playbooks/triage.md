---
name: triage
description: Run the architect over the issue queue - every open `triage` issue is assessed against the architecture and accepted ADRs and becomes a `backlog` spec, `needs-decision` or closed; stale `backlog` issues go back to triage first. Use for "triage", "triage #42", "triage the queue", and from a scheduled job.
argument-hint: "[issue#...] [stale-only] [architect=strong] [parallel=3]"
---

# triage: issues to backlog specs

Arguments: `$ARGUMENTS`. Issue numbers limit the run to those issues. `stale-only` only runs the staleness check.
`architect` is the tier of the architect sub-agents (default `strong`, see `agents/README.md`), `parallel` how many run at once (default 3).

## Authorization

Invoking this playbook is the human's request to edit issue bodies, labels and relations, comment, close issues that
are duplicates, done or out of scope, and open PRs with Proposed ADRs. It never authorizes code changes, merging,
or setting an ADR to Accepted.

## 1. Stale backlog back to triage

```bash
scripts/triage-stale.sh --backlog --relabel
```

Issues without a fingerprint (`NO-FINGERPRINT`) were approved before this flow or by hand: relabel them to
`triage` as well, so the architect writes a fingerprint.

`stale-only` ends here: report the counts.

## 2. Queue

```bash
gh issue list --state open --label triage --limit 200 --json number,title,assignees,labels,updatedAt \
  --jq 'sort_by(.updatedAt)'
```

Oldest first. Skip issues labelled `needs-decision` unless a human commented after the architect's last comment
(then the decision is in: re-assess).

## 3. Architect agents

Start up to `parallel` sub-agents with role `architect` at tier `<architect>` at once, one batch of
issues each (5-10 issues; related issues in the same batch so one architect sees them together):

```
Triage these issues: #a, #b, #c.
Base branch: <base> at <origin/base short sha>.
Follow agents/roles/architect.md. Report the counts and one line per issue: outcome and why.
```

Two architects must never get the same issue.

## 4. Report

To the human (their language, plain words): how many issues were approved into the backlog, sent to a decision
(with links and the question in one line each), closed, re-validated without change, rewritten after going stale.
Decisions waiting for a human go first.

Append the counts to `.dev/triage/log.tsv` (`date  seen  approved  unchanged  rewritten  decision  closed`): the
team tunes the staleness thresholds in `scripts/ship.config.sh` from it (many `unchanged` re-triages: raise them;
workers reporting wrong premises on backlog issues: lower them).
